from typing import Optional

from xsdata.exceptions import XmlContextError
from xsdata.formats.dataclass.models.elements import XmlMeta, XmlVar
from xsdata.formats.dataclass.parsers.config import ParserConfig
from xsdata.formats.dataclass.parsers.mixins import XmlNode
from xsdata.formats.dataclass.parsers.utils import ParserUtils


class PrimitiveNode(XmlNode):
    """XmlNode for text elements with simple type values.

    Args:
        meta: The parent xml meta instance
        var: The xml var instance
        ns_map: The element namespace prefix-URI map
        config: The parser config instance
    """
    __slots__ = 'config', 'meta', 'ns_map', 'var'

    def __init__(self, meta: XmlMeta, var: XmlVar, ns_map: dict, config:
        ParserConfig):
        """Initialize the xml node."""
        self.meta = meta
        self.var = var
        self.ns_map = ns_map
        self.config = config

    def bind(self, qname: str, text: Optional[str], tail: Optional[str],
        objects: list) -> bool:
        """Bind the parsed data into an object for the ending element.

        This entry point is called when a xml element ends and is
        responsible to parse the current element attributes/text/tail
        content.

        Args:
            qname: The element qualified name
            text: The element text content
            tail: The element tail content
            objects: The list of intermediate parsed objects

        Returns:
            Whether the binding process was successful or not.
        """
        if text is None:
            return False

        value = ParserUtils.parse_value(text, self.var.types)
        objects.append((qname, self.var, value))
        return True

    def child(self, qname: str, attrs: dict, ns_map: dict, position: int
        ) -> XmlNode:
        """Raise an exception if there is a child element inside this node."""
        raise XmlContextError(f"Primitive types cannot have children: {qname}")
