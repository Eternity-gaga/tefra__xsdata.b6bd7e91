from xsdata.codegen.mixins import ContainerHandlerInterface
from xsdata.codegen.models import Class
from xsdata.logger import logger


class FilterClasses(ContainerHandlerInterface):
    """Filter classes for code generation based on the configuration strategy."""

    __slots__ = ()

    def run(self) -> None:
        """Main entrypoint to filter the class container.

        In order for a class to be considered global it has
        to be derived from an element, complexType, a binding
        operation or message

        If no global types exist, all classes will be generated.
        """
        classes = self.filter_all_globals()
        if classes:
            self.container.set(classes)
        else:
            logger.warning("No global types exist, will generate all types.")

    def filter_all_globals(self) -> list[Class]:
        """Filter all globals and any referenced types.

        This filter is trying to remove unused simple
        types.

        Returns:
            The list of classes for generation.
        """
        global_classes = []
        all_classes = self.container.data
    
        # First identify all global classes (elements, complexTypes, etc.)
        for cls in all_classes:
            if any(tag in cls.tags for tag in ("element", "complexType", "binding", "operation", "message")):
                global_classes.append(cls)
    
        if not global_classes:
            return []
    
        # Now find all classes referenced by global classes (directly or indirectly)
        result = set(global_classes)
        queue = list(global_classes)
    
        while queue:
            current = queue.pop()
            for dep in current.dependencies():
                if dep not in result:
                    result.add(dep)
                    queue.append(dep)
    
        return list(result)
