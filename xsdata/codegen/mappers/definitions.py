import itertools
from collections.abc import Iterator
from typing import Optional

from xsdata.codegen.models import Attr, AttrType, Class, Restrictions, Status
from xsdata.formats.dataclass.models.generics import AnyElement
from xsdata.logger import logger
from xsdata.models.enums import DataType, Namespace, Tag
from xsdata.models.wsdl import (
    Binding,
    BindingMessage,
    BindingOperation,
    Definitions,
    Part,
    PortType,
    PortTypeMessage,
    PortTypeOperation,
    ServicePort,
)
from xsdata.utils import collections, namespaces, text


class DefinitionsMapper:
    """Map a definitions instance to message and service classes.

    Currently, only SOAP 1.1 bindings with rpc/document style is
    supported.
    """

    @classmethod
    def map(cls, definitions: Definitions) -> list[Class]:
        """Main entrypoint for this mapper.

        Iterates over their services and their ports and build
        the binding and service classes.

        Args:
            definitions: The definitions instance to map.

        Returns:
            The generated class instances
        """
        result = []
        for service in definitions.services:
            for port in service.ports:
                result.extend(cls.map_port(definitions, port))
        return result

    @classmethod
    def map_port(cls, definitions: Definitions, port: ServicePort) -> Iterator[Class]:
        """Map a service port into binding and service classes.

        Match a ServicePort to a Binding and PortType object and
        delegate the process to the next entry point.

        Args:
            definitions: The definitions instance
            port: The service port instance

        Yields:
            An iterator of class instances.
        """
        binding = collections.find(definitions.bindings, port.binding)
        if not binding:
            logger.warning("Binding not found: %s", port.binding)
            return

        port_type = collections.find(definitions.port_types, binding.type)
        if not port_type:
            logger.warning("Port type not found: %s", binding.type)
            return

        config = cls.attributes(binding.extended)
        if not config.get("transport"):
            logger.warning("Binding transport not specified")
            return

        yield from cls.map_binding(definitions, binding, port_type, config)

    @classmethod
    def map_binding(cls, definitions: Definitions, binding: Binding,
                  port_type: PortType, config: dict) -> Iterator[Class]:
        """Map binding operations into binding and service classes.

        Match every BindingOperation to a PortTypeOperation and
        delegate the process for each operation to the next entry point.

        Args:
            definitions: The definitions instance
            binding: The binding instance
            port_type: The port type instance
            config: Configuration dictionary

        Yields:
            An iterator of class instances.
        """
        for binding_operation in binding.operations:
            port_type_operation = collections.find(
                port_type.operations, binding_operation.name
            )
            if not port_type_operation:
                logger.warning("Port type operation not found: %s", binding_operation.name)
                continue

            yield from cls.map_binding_operation(
                definitions, binding_operation, port_type_operation, config, binding_operation.name
            )

    @classmethod
    def map_binding_operation(cls, definitions: Definitions,
                            binding_operation: BindingOperation,
                            port_type_operation: PortTypeOperation,
                            config: dict, name: str) -> Iterator[Class]:
        """Map a binding operation to a service and binding classes.

        Convert a BindingOperation to a service class and delegate
        the process of all the message classes to the next entry point.

        Args:
            definitions: The definitions instance
            binding_operation: The binding operation instance
            port_type_operation: The port type operation instance
            config: Configuration dictionary
            name: The operation name

        Yields:
            An iterator of class instances.
        """
        style = config.get("style", "document")
        namespace = cls.operation_namespace(config)

        yield from cls.map_binding_operation_messages(
            definitions,
            binding_operation,
            port_type_operation,
            name,
            style,
            namespace,
        )

    @classmethod
    def map_binding_operation_messages(cls, definitions: Definitions,
                                     binding_operation: BindingOperation,
                                     port_type_operation: PortTypeOperation,
                                     name: str, style: str,
                                     namespace: Optional[str]) -> Iterator[Class]:
        """Map the binding operation messages to binding classes.

        Args:
            definitions: The definitions instance
            binding_operation: The binding operation instance
            port_type_operation: The port type operation instance
            name: The operation name
            style: The operation style
            namespace: The operation namespace

        Yields:
            An iterator of class instances.
        """
        for binding_message in binding_operation.messages:
            port_type_message = collections.find(
                port_type_operation.messages, binding_message.name
            )
            if not port_type_message:
                logger.warning("Port type message not found: %s", binding_message.name)
                continue

            operation = None
            if binding_message.name != port_type_message.name:
                operation = binding_message.name

            yield cls.build_envelope_class(
                definitions,
                binding_message,
                port_type_message,
                name,
                style,
                namespace,
                operation,
            )

    @classmethod
    def build_envelope_fault(cls, definitions: Definitions,
                           port_type_operation: PortTypeOperation,
                           target: Class):
        """Add an inner message fault class with default fields.

        Args:
            definitions: The definitions instance
            port_type_operation: The port type operation instance
            target: The target class instance
        """
        fault_class = cls.build_inner_class(target, "Fault")
        fault_class.status = Status.RAW
        fault_class.attrs.append(
            cls.build_attr("faultcode", "faultcode", native=True)
        )
        fault_class.attrs.append(
            cls.build_attr("faultstring", "faultstring", native=True)
        )
        fault_class.attrs.append(
            cls.build_attr("faultactor", "faultactor", native=True)
        )
        fault_class.attrs.append(
            cls.build_attr("detail", "detail", native=True)
        )

    @classmethod
    def build_envelope_class(cls, definitions: Definitions,
                           binding_message: BindingMessage,
                           port_type_message: PortTypeMessage,
                           name: str, style: str,
                           namespace: Optional[str],
                           operation: Optional[str]) -> Class:
        """Map the binding message to an envelope class.

        Args:
            definitions: The definitions instance
            binding_message: The port type message instance
            port_type_message: The port type message instance
            name: The class name
            style: The operation style e.g. rpc
            namespace: The operation namespace
            operation: The custom operation name, if it's empty
                the message name will be used instead

        Returns:
            The class instance.
        """
        ns_map = namespaces.load_prefix_map(definitions.target_namespace)
        result = Class(
            qname=namespaces.build_qname(definitions.target_namespace, name),
            status=Status.RAW,
        )

        if style == "rpc":
            message_class = cls.build_message_class(definitions, port_type_message)
            result.inner.append(message_class)
            result.attrs.append(
                cls.build_attr(
                    name=message_class.name,
                    qname=message_class.name,
                    namespace=namespace,
                    reference=message_class.id,
                )
            )
        else:
            for attr in cls.map_port_type_message(operation, port_type_message, namespace):
                result.attrs.append(attr)

        return result

    @classmethod
    def build_message_class(cls, definitions: Definitions,
                          port_type_message: PortTypeMessage) -> Class:
        """Map the input/output message of a rpc style operation.

        Args:
            definitions: The definitions instance
            port_type_message: The port type message instance

        Returns:
            The class instance.
        """
        ns_map = namespaces.load_prefix_map(definitions.target_namespace)
        result = Class(
            qname=namespaces.build_qname(definitions.target_namespace, port_type_message.name),
            status=Status.RAW,
        )

        for attr in cls.map_binding_message_parts(
            definitions,
            port_type_message.message,
            port_type_message.extended,
            ns_map,
        ):
            result.attrs.append(attr)

        return result

    @classmethod
    def build_inner_class(cls, target: Class, name: str,
                        namespace: Optional[str] = None) -> Class:
        """Build or retrieve an inner class.

        This helper will also create a forward reference attribute for
        the parent class.

        Args:
            target: The parent class instance
            name: The inner class name
            namespace: The inner class namespace

        Returns:
            The inner class instance.
        """
        inner = collections.find(target.inner, name)
        if not inner:
            inner = Class(
                qname=namespaces.build_qname(target.namespace, name),
                status=Status.RAW,
            )
            target.inner.append(inner)
            target.attrs.append(
                cls.build_attr(
                    name=name,
                    qname=name,
                    namespace=namespace,
                    reference=inner.id,
                )
            )

        return inner

    @classmethod
    def map_port_type_message(cls, operation: Optional[str],
                           message: PortTypeMessage,
                           namespace: Optional[str]) -> Iterator[Attr]:
        """Build an attribute for the given port type message.

        Args:
            operation: The operation name, use the message name
                if it's empty
            message: The port type message instance
            namespace: The operation namespace

        Yields:
            An iterator of class attrs.
        """
        name = operation or message.name
        yield cls.build_attr(
            name=name,
            qname=name,
            namespace=namespace,
        )

    @classmethod
    def map_binding_message_parts(cls, definitions: Definitions,
                                message: str, extended: AnyElement,
                                ns_map: dict) -> Iterator[Attr]:
        """Find a Message instance and map its parts to attrs.

        Args:
            definitions: The definitions instance
            message: The message qualified name
            extended: The related extended element
            ns_map: The namespace prefix-URI map

        Yields:
            An iterator of class attrs.
        """
        msg = collections.find(definitions.messages, message)
        if not msg:
            logger.warning("Message not found: %s", message)
            return

        yield from cls.build_parts_attributes(msg.parts, ns_map)

    @classmethod
    def build_parts_attributes(cls, parts: list[Part],
                             ns_map: dict) -> Iterator[Attr]:
        """Build attributes for the given list of parts.

        Args:
            parts: A list of part instances
            ns_map: The namespace prefix-URI map

        Yields:
            An iterator of class attrs.
        """
        for part in parts:
            yield cls.build_attr(
                name=part.name,
                qname=part.name,
                namespace=namespaces.target_uri(part.element, ns_map),
            )

    @classmethod
    def operation_namespace(cls, config: dict) -> Optional[str]:
        """Return the operation namespace by the operation transport.

        Args:
            config: The operation configuration

        Returns:
            The operation namespace string or None if transport is not soap.
        """
        transport = config.get("transport")
        if transport and transport.startswith(Namespace.SOAP_11.uri):
            return config.get("namespace")

        return None

    @classmethod
    def attributes(cls, elements: Iterator[AnyElement]) -> dict:
        """Return all attributes from all extended elements as a dictionary.

        Args:
            elements: An iterator of generic elements

        Returns:
            A key-value mapping of the xml attributes.
        """
        result = {}
        for element in elements:
            if element.attributes:
                result.update(element.attributes)
        return result

    @classmethod
    def build_attr(cls, name: str, qname: str, native: bool = False,
                 forward: bool = False, namespace: Optional[str] = None,
                 default: Optional[str] = None, reference: int = 0) -> Attr:
        """Helper method to build an attr instance.

        Args:
            name: The attr name
            qname: The attr qualified name
            native: Whether the type is native
            forward: Whether the type is a forward reference
            namespace: The attr namespace
            default: The attr default value
            reference: The class id reference, if any

        Returns:
            The new attr instance.
        """
        return Attr(
            name=name,
            default=default,
            types=[AttrType(qname=qname, native=native, forward=forward)],
            tag=Tag.ELEMENT,
            namespace=namespace,
            restrictions=Restrictions(),
            reference=reference,
        )
