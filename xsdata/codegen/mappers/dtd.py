import sys
from collections.abc import Iterator
from typing import Any, Optional

from xsdata.codegen.models import Attr, AttrType, Class, Extension, Restrictions
from xsdata.models.dtd import (
    Dtd,
    DtdAttribute,
    DtdAttributeDefault,
    DtdAttributeType,
    DtdContent,
    DtdContentOccur,
    DtdContentType,
    DtdElement,
    DtdElementType,
)
from xsdata.models.enums import DataType, Tag
from xsdata.utils.constants import DEFAULT_ATTR_NAME


class DtdMapper:
    """Maps a Dtd instance to a list of class instances."""

    @classmethod
    def map(cls, dtd: Dtd) -> Iterator[Class]:
        """Map the given Dtd instance to a list of classes.

        Args:
            dtd: The Dtd instance to be mapped

        Yields:
            An iterator of mapped classes.
        """
        for element in dtd.elements:
            yield cls.build_class(element, dtd.location)

    @classmethod
    def build_class(cls, element: DtdElement, location: str) -> Class:
        """Build a class for the given element.

        Args:
            element: The dtd element to be mapped
            location: The location of dtd resource

        Returns:
            The mapped class instance.
        """
        class_obj = Class(
            qname=element.name,
            tag=Tag.ELEMENT,
            location=location,
            module=None,
            ns_map={},
        )

        if element.type == DtdElementType.EMPTY:
            return class_obj

        cls.build_attributes(class_obj, element)
        cls.build_elements(class_obj, element)

        return class_obj

    @classmethod
    def build_attributes(cls, target: Class, element: DtdElement):
        """Build attributes from the dtd element attributes.

        Args:
            target: The target class instance
            element: The dtd element containing attributes
        """
        for attribute in element.attributes:
            cls.build_attribute(target, attribute)

    @classmethod
    def build_attribute(cls, target: Class, attribute: DtdAttribute):
        """Build an attr from a dtd attribute.

        Args:
            target: The target class instance
            attribute: The dtd attribute to be mapped
        """
        attr = Attr(
            name=attribute.name,
            types=[cls.build_attribute_type(target, attribute)],
            tag=Tag.ATTRIBUTE,
            restrictions=Restrictions(),
        )

        cls.build_attribute_restrictions(attr, attribute.default, attribute.value)
        target.attrs.append(attr)

    @classmethod
    def build_attribute_restrictions(cls, attr: Attr, default: DtdAttributeDefault, default_value: Optional[str]):
        """Build attribute restrictions based on DtdAttributeDefault.

        Args:
            attr: The target attr instance
            default: The default attribute type
            default_value: The default value
        """
        if default == DtdAttributeDefault.REQUIRED:
            attr.restrictions.required = True
        elif default == DtdAttributeDefault.FIXED:
            attr.restrictions.fixed = True
            if default_value is not None:
                attr.default = default_value

    @classmethod
    def build_attribute_type(cls, target: Class, attribute: DtdAttribute) -> AttrType:
        """Build attribute type based on the dtd attribute.

        Args:
            target: The target class instance
            attribute: The dtd attribute to be mapped

        Returns:
            The mapped attr type instance.
        """
        if attribute.type == DtdAttributeType.ID:
            return AttrType(qname=str(DataType.ID.value), native=True)
        elif attribute.type == DtdAttributeType.IDREF:
            return AttrType(qname=str(DataType.IDREF.value), native=True)
        elif attribute.type == DtdAttributeType.IDREFS:
            return AttrType(qname=str(DataType.IDREFS.value), native=True)
        elif attribute.type == DtdAttributeType.ENTITY:
            return AttrType(qname=str(DataType.ENTITY.value), native=True)
        elif attribute.type == DtdAttributeType.ENTITIES:
            return AttrType(qname=str(DataType.ENTITIES.value), native=True)
        elif attribute.type == DtdAttributeType.NMTOKEN:
            return AttrType(qname=str(DataType.NMTOKEN.value), native=True)
        elif attribute.type == DtdAttributeType.NMTOKENS:
            return AttrType(qname=str(DataType.NMTOKENS.value), native=True)
        else:
            return AttrType(qname=str(DataType.STRING.value), native=True)

    @classmethod
    def build_elements(cls, target: Class, element: DtdElement):
        """Build attrs from the dtd element.

        Args:
            target: The target class instance
            element: The dtd containing elements.
        """
        if element.content is not None:
            cls.build_content(target, element.content)

    @classmethod
    def build_mixed_content(cls, target: Class, content: DtdContent):
        """Mark class to support mixed content.

        Args:
            target: The target class instance
            content: The dtd content instance
        """
        target.mixed = True

    @classmethod
    def build_extension(cls, target: Class, data_type: DataType):
        """Add a xsd native type as class extension.

        Args:
            target: The target class instance
            data_type: The data type instance
        """
        target.extensions.append(Extension(type=AttrType(qname=str(data_type.value), native=True)))

    @classmethod
    def build_content(cls, target: Class, content: DtdContent, **kwargs: Any):
        """Build class content.

        Args:
            target: The target class instance
            content: The dtd content instance.
            **kwargs: Additional restriction arguments.
        """
        if content.type == DtdContentType.MIXED:
            cls.build_mixed_content(target, content)
            cls.build_content_tree(target, content, **kwargs)
        elif content.type == DtdContentType.TEXT:
            cls.build_extension(target, DataType.STRING)
        else:
            cls.build_content_tree(target, content, **kwargs)

    @classmethod
    def build_content_tree(cls, target: Class, content: DtdContent, **kwargs: Any):
        """Build the class content tree.

        Args:
            target: The target class instance
            content: The dtd content instance
            **kwargs: Additional restriction arguments
        """
        restrictions = cls.build_restrictions(content.occur, **kwargs)

        if content.type == DtdContentType.ELEMENT:
            cls.build_element(target, content.name, restrictions)
        elif content.type == DtdContentType.PROCESSING_INSTRUCTION:
            cls.build_value(target, restrictions)
        elif content.type == DtdContentType.ENUMERATION:
            cls.build_enumeration(target, content.name, content.values)

    @classmethod
    def build_occurs(cls, occur: DtdContentOccur) -> dict:
        """Calculate min/max occurs from the dtd content occur instance.

        Args:
            occur: The dtd content occur instance.

        Returns:
            The min/max occurs restrictions dictionary
        """
        min_occurs = 1
        max_occurs = 1

        if occur == DtdContentOccur.OPTIONAL:
            min_occurs = 0
        elif occur == DtdContentOccur.ZERO_OR_MORE:
            min_occurs = 0
            max_occurs = None
        elif occur == DtdContentOccur.ONE_OR_MORE:
            max_occurs = None

        return {"min_occurs": min_occurs, "max_occurs": max_occurs}

    @classmethod
    def build_restrictions(cls, occur: DtdContentOccur, **kwargs: Any) -> Restrictions:
        """Map the dtd content occur instance to a restriction instance.

        Args:
            occur: The DtdContentOccur to be mapped
            **kwargs: Additional restriction arguments

        Returns:
            The mapped restrictions instance.
        """
        occurs = cls.build_occurs(occur)
        restrictions = Restrictions(**occurs)
        for key, value in kwargs.items():
            setattr(restrictions, key, value)
        return restrictions

    @classmethod
    def build_element(cls, target: Class, name: str, restrictions: Restrictions):
        """Build an element attr for the target class instance.

        Args:
            target: The target class instance
            name: The attr name
            restrictions: The attr restrictions
        """
        attr = Attr(
            name=name,
            types=[AttrType(qname=name)],
            tag=Tag.ELEMENT,
            restrictions=restrictions,
        )
        target.attrs.append(attr)

    @classmethod
    def build_value(cls, target: Class, restrictions: Restrictions):
        """Build a value attr for the target class instance.

        Args:
            target: The target class instance
            restrictions: The attr restrictions
        """
        attr = Attr(
            name=DEFAULT_ATTR_NAME,
            types=[AttrType(qname=str(DataType.STRING.value), native=True)],
            tag=Tag.SIMPLE_TYPE,
            restrictions=restrictions,
        )
        target.attrs.append(attr)

    @classmethod
    def build_enumeration(cls, target: Class, name: str, values: list[str]):
        """Build a nested enumeration class from the given values list.

        Args:
            target: The target class instance
            name: The attr/enum class name
            values: The enumeration values
        """
        enum_class = Class(
            qname=f"{target.name}_{name}",
            tag=Tag.SIMPLE_TYPE,
            location=target.location,
            module=target.module,
            ns_map=target.ns_map,
        )

        for value in values:
            attr = Attr(
                name=value,
                types=[AttrType(qname=str(DataType.STRING.value), native=True)],
                tag=Tag.ENUMERATION,
                restrictions=Restrictions(),
            )
            enum_class.attrs.append(attr)

        target.inner.append(enum_class)

        attr = Attr(
            name=name,
            types=[AttrType(qname=enum_class.qname)],
            tag=Tag.ELEMENT,
            restrictions=Restrictions(),
        )
        target.attrs.append(attr)
