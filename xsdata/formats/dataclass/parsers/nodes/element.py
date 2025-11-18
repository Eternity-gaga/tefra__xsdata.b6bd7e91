from itertools import starmap
from typing import Any, Optional

from xsdata.exceptions import ParserError
from xsdata.formats.converter import converter
from xsdata.formats.dataclass.context import XmlContext
from xsdata.formats.dataclass.models.elements import XmlMeta, XmlVar
from xsdata.formats.dataclass.parsers import nodes
from xsdata.formats.dataclass.parsers.config import ParserConfig
from xsdata.formats.dataclass.parsers.mixins import XmlNode
from xsdata.formats.dataclass.parsers.utils import ParserUtils, PendingCollection
from xsdata.logger import logger
from xsdata.models.enums import DataType, Namespace
from xsdata.utils.namespaces import target_uri


class ElementNode(XmlNode):
    """XmlNode for complex elements.

    Args:
        meta: The class binding metadata instance
        attrs: The element attributes
        ns_map: The element namespace prefix-URI map
        config: The parser config instance
        context: The models context instance
        position: The current objects length, everything after
            this position are considered children of this node.
        mixed: Specifies whether this node supports mixed content.
        derived_factory: Derived element factory
        xsi_type: The xml type substitution
        xsi_nil: Specifies whether element has the xsi:nil attribute

    Attributes:
        assigned: A set to store the processed sub-nodes
        tail_processed: Whether the tail process is consumed
    """
    __slots__ = ('assigned', 'attrs', 'config', 'context',
        'derived_factory', 'meta', 'mixed', 'ns_map', 'position',
        'tail_processed', 'xsi_nil', 'xsi_type')

    def __init__(self, meta: XmlMeta, attrs: dict, ns_map: dict, config:
        ParserConfig, context: XmlContext, position: int, mixed: bool=False,
        derived_factory: Optional[type]=None, xsi_type: Optional[str]=None,
        xsi_nil: Optional[bool]=None):
        """Initialize the xml node."""
        self.meta = meta
        self.attrs = attrs
        self.ns_map = ns_map
        self.config = config
        self.context = context
        self.position = position
        self.mixed = mixed
        self.derived_factory = derived_factory
        self.xsi_type = xsi_type
        self.xsi_nil = xsi_nil
        self.assigned = set()
        self.tail_processed = False

    def bind(self, qname: str, text: Optional[str], tail: Optional[str],
        objects: list[Any]) -> bool:
        """Bind the parsed data into an object for the ending element."""
        params = {}
        self.bind_attrs(params)
        self.bind_objects(params, objects)
        self.bind_content(params, text, tail, objects)
        
        if self.xsi_nil and not params:
            return True
            
        obj = self.context.build(
            clazz=self.meta.clazz,
            params=params,
            clazz_factory=self.derived_factory
        )
        
        if obj is not None:
            objects.append(obj)
            return True
        return False

    def bind_content(self, params: dict, text: Optional[str], tail:
        Optional[str], objects: list[Any]) -> None:
        """Parse the text and tail content."""
        if not self.bind_text(params, text):
            if self.mixed and objects:
                var = self.meta.find_any_text_var()
                if var is not None:
                    self.bind_mixed_objects(params, var, objects)
        
        if tail and not self.tail_processed:
            var = self.meta.find_tail_var()
            if var is not None:
                self.bind_var(params, var, tail)
                self.tail_processed = True

    def bind_attrs(self, params: dict[str, Any]) -> None:
        """Parse the element attributes."""
        for qname, value in self.attrs.items():
            var = self.meta.find_attr_var(qname)
            if var is not None:
                self.bind_attr(params, var, value)
                self.assigned.add(var.name)
            else:
                var = self.meta.find_any_attr_var()
                if var is not None:
                    self.bind_any_attr(params, var, qname, value)
                elif self.config.fail_on_unknown_attributes:
                    raise ParserError(f"Unknown attribute: {qname}")

    def bind_attr(self, params: dict, var: XmlVar, value: Any) -> None:
        """Parse an element attribute."""
        if var.init:
            params[var.name] = converter.deserialize(value, var.types, var.format)

    def bind_any_attr(self, params: dict, var: XmlVar, qname: str, value: Any
        ) -> None:
        """Parse an element attribute to a wildcard field."""
        if var.init:
            if var.name not in params:
                params[var.name] = {}
            params[var.name][qname] = value

    def bind_objects(self, params: dict, objects: list) -> None:
        """Bind children objects."""
        for obj in objects[self.position:]:
            qname = getattr(obj, "qname", None)
            if qname is None or not self.bind_object(params, qname, obj):
                var = self.meta.find_any_var()
                if var is not None:
                    self.bind_wild_var(params, var, qname, obj)
                else:
                    logger.warning("Unknown child element: %s", qname)

    def bind_object(self, params: dict, qname: str, value: Any) -> bool:
        """Bind a child object."""
        var = self.meta.find_var(qname)
        if var is not None and var.name not in self.assigned:
            return self.bind_var(params, var, value)
        return False

    @classmethod
    def bind_var(cls, params: dict, var: XmlVar, value: Any) -> bool:
        """Bind a child object to an element field."""
        if not var.init:
            return True
            
        if var.list_element:
            if var.name not in params:
                params[var.name] = []
            params[var.name].append(value)
        else:
            if var.name in params:
                return False
            params[var.name] = value
        return True

    def bind_wild_var(self, params: dict, var: XmlVar, qname: str, value: Any
        ) -> bool:
        """Bind a child object to a wildcard field."""
        if not var.init:
            return True
            
        if var.list_element:
            if var.name not in params:
                params[var.name] = []
            params[var.name].append(self.prepare_generic_value(qname, value))
        else:
            if var.name in params:
                existing = params[var.name]
                params[var.name] = self.prepare_generic_value(None, existing)
                params[var.name].children.append(
                    self.prepare_generic_value(qname, value)
                )
            else:
                params[var.name] = self.prepare_generic_value(qname, value)
        return True

    def bind_mixed_objects(self, params: dict, var: XmlVar, objects: list
        ) -> None:
        """Bind children objects to a mixed content wildcard field."""
        if var.list_element:
            if var.name not in params:
                params[var.name] = []
            params[var.name].extend(
                self.prepare_generic_value(None, obj) for obj in objects[self.position:]
            )
        else:
            if var.name in params:
                existing = params[var.name]
                params[var.name] = self.prepare_generic_value(None, existing)
                params[var.name].children.extend(
                    self.prepare_generic_value(None, obj) for obj in objects[self.position:]
                )
            else:
                params[var.name] = self.prepare_generic_value(None, objects[self.position])

    def prepare_generic_value(self, qname: Optional[str], value: Any) -> Any:
        """Wrap primitive text nodes in a generic element."""
        if hasattr(value, "__dataclass_fields__"):
            return value
            
        return nodes.GenericElement(
            qname=qname,
            text=str(value) if value is not None else None,
            children=[],
            attributes={}
        )

    def bind_text(self, params: dict, text: Optional[str]) -> bool:
        """Bind the element text content."""
        if not text:
            return False
            
        var = self.meta.find_text_var()
        if var is not None:
            self.bind_var(params, var, text)
            return True
            
        var = self.meta.find_any_text_var()
        if var is not None:
            return self.bind_wild_text(params, var, text, None)
            
        return False

    def bind_wild_text(self, params: dict, var: XmlVar, text: Optional[str],
        tail: Optional[str]) -> bool:
        """Bind the element text and tail content to a wildcard field."""
        if not var.init:
            return True
            
        if var.list_element:
            if var.name not in params:
                params[var.name] = []
            if text:
                params[var.name].append(self.prepare_generic_value(None, text))
            if tail:
                params[var.name].append(self.prepare_generic_value(None, tail))
        else:
            if var.name in params:
                existing = params[var.name]
                params[var.name] = self.prepare_generic_value(None, existing)
                if text:
                    params[var.name].children.append(
                        self.prepare_generic_value(None, text)
                    )
                if tail:
                    params[var.name].children.append(
                        self.prepare_generic_value(None, tail)
                    )
            else:
                params[var.name] = self.prepare_generic_value(None, text or tail)
        return True

    def child(self, qname: str, attrs: dict, ns_map: dict, position: int
        ) -> XmlNode:
        """Initialize the next child node to be queued, when an element starts."""
        for var in self.meta.vars:
            node = self.build_node(qname, var, attrs, ns_map, position)
            if node is not None:
                return node
                
        var = self.meta.find_any_var()
        if var is not None:
            return nodes.WildcardNode(
                var=var,
                attrs=attrs,
                ns_map=ns_map,
                config=self.config,
                context=self.context,
                position=position,
                derived_factory=self.derived_factory
            )
            
        raise ParserError(f"Unknown child element: {qname}")

    def build_node(self, qname: str, var: XmlVar, attrs: dict, ns_map: dict,
        position: int) -> Optional[XmlNode]:
        """Build the next child node based on the xml var instance."""
        if not var.is_element(qname):
            return None
            
        self.assigned.add(var.name)
        
        if var.elements and var.clazz:
            return self.build_element_node(
                clazz=var.clazz,
                derived=var.derived,
                nillable=var.nillable,
                attrs=attrs,
                ns_map=ns_map,
                position=position,
                derived_factory=self.derived_factory,
                xsi_type=attrs.get(f"{Namespace.XSI.uri}type"),
                xsi_nil=ParserUtils.to_bool(attrs.get(f"{Namespace.XSI.uri}nil"))
            )
            
        if var.any_type:
            return nodes.WildcardNode(
                var=var,
                attrs=attrs,
                ns_map=ns_map,
                config=self.config,
                context=self.context,
                position=position,
                derived_factory=self.derived_factory
            )
            
        return nodes.ElementNode(
            meta=self.context.fetch(var.types[0], var.qname),
            attrs=attrs,
            ns_map=ns_map,
            config=self.config,
            context=self.context,
            position=position,
            derived_factory=self.derived_factory
        )

    def build_element_node(self, clazz: type, derived: bool, nillable: bool,
        attrs: dict, ns_map: dict, position: int, derived_factory: type,
        xsi_type: Optional[str]=None, xsi_nil: Optional[bool]=None) -> Optional[
        'ElementNode']:
        """Build the next element child node."""
        if xsi_type:
            clazz = self.context.find_type(xsi_type)
            if clazz is None:
                return None
                
        meta = self.context.fetch(clazz)
        return ElementNode(
            meta=meta,
            attrs=attrs,
            ns_map=ns_map,
            config=self.config,
            context=self.context,
            position=position,
            mixed=meta.mixed_content,
            derived_factory=derived_factory if derived else None,
            xsi_type=xsi_type,
            xsi_nil=xsi_nil
        )
