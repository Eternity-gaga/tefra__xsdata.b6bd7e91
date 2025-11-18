from collections.abc import Iterator

from xsdata.codegen.mixins import (
    ContainerInterface,
    RelativeHandlerInterface,
)
from xsdata.codegen.models import AttrType, Class


class DetectCircularReferences(RelativeHandlerInterface):
    """Accurately detect circular dependencies between classes.

    Args:
        container: The class container instance

    Attributes:
        reference_types: A map of class refs to dependency types
    """
    __slots__ = 'container', 'reference_types'

    def __init__(self, container: ContainerInterface):
        """Initialize the class."""
        self.container = container
        self.reference_types = {}

    def process(self, target: Class) -> None:
        """Go through all the attr types and find circular references.

        Args:
            target: The class to inspect and update
        """
        self.build_reference_types()
        
        for attr in target.attrs:
            self.process_types(attr.types, target.ref)

    def process_types(self, types: list[AttrType], class_reference: int) -> None:
        """Go through the types and find circular references.

        Args:
            types: A list attr/choice type instances
            class_reference: The parent attr/choice class reference
        """
        for attr_type in types:
            if attr_type.reference is not None and self.is_circular(attr_type.reference, class_reference):
                attr_type.circular = True

    def is_circular(self, start: int, stop: int) -> bool:
        """Detect if the start reference leads to the stop reference.

        The procedure is a dfs search to avoid max recursion errors.

        Args:
            start: The attr type reference
            stop: The parent class reference

        Returns:
            Whether the start reference leads back to the stop reference.
        """
        if start not in self.reference_types:
            return False
            
        visited = set()
        stack = [start]
        
        while stack:
            current = stack.pop()
            if current == stop:
                return True
                
            if current not in visited:
                visited.add(current)
                for neighbor in self.reference_types.get(current, []):
                    stack.append(neighbor)
                    
        return False

    def build_reference_types(self) -> None:
        """Build the reference types mapping."""
        self.reference_types.clear()
        
        for cls in self.container:
            for attr in cls.attrs:
                for attr_type in attr.types:
                    if attr_type.reference is not None:
                        if cls.ref not in self.reference_types:
                            self.reference_types[cls.ref] = []
                        self.reference_types[cls.ref].append(attr_type.reference)
