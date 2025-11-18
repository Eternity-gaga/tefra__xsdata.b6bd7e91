from dataclasses import dataclass, field
from typing import Optional

from xsdata.formats.dataclass.models.elements import XmlType, XmlVar
from xsdata.formats.dataclass.parsers.bases import NodeParser, Parsed
from xsdata.formats.dataclass.parsers.handlers import default_handler
from xsdata.formats.dataclass.parsers.mixins import XmlHandler, XmlNode
from xsdata.formats.dataclass.parsers.nodes.wildcard import WildcardNode
from xsdata.utils import namespaces


@dataclass
class TreeParser(NodeParser):
    """Bind xml nodes to a tree of AnyElement objects."""
    handler: type[XmlHandler] = field(default=default_handler())

    def start(self, clazz: Optional[type], queue: list[XmlNode], objects:
        list[Parsed], qname: str, attrs: dict, ns_map: dict) ->None:
        """Build and queue the XmlNode for the starting element.

        Args:
            clazz: The target class type, auto locate if omitted
            queue: The XmlNode queue list
            objects: The list of all intermediate parsed objects
            qname: The element qualified name
            attrs: The element attributes
            ns_map: The element namespace prefix-URI map
        """
        node = WildcardNode(
            qname=qname,
            attrs=attrs,
            ns_map=ns_map,
            handler=self.handler,
            position=len(objects),
        )
        queue.append(node)
