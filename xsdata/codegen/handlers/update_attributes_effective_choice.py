from collections import defaultdict

from xsdata.codegen.mixins import HandlerInterface
from xsdata.codegen.models import Attr, Class, get_restriction_choice
from xsdata.utils import collections


class UpdateAttributesEffectiveChoice(HandlerInterface):
    """Detect implied repeated choices and update them.

    valid eg: <a/><b/><a/><c/>
    symmetrical sequence: <a/><b/><a/><b/>
    """
    __slots__ = ()

    def process(self, target: Class) -> None:
        """Process entrypoint for classes.

        Ignore enumerations, for performance reasons.

        Args:
            target: The target class instance
        """
        if target.is_enumeration:
            return

        groups = self.group_repeating_attrs(target)
        if len(groups) > 0:
            target.attrs = self.merge_attrs(target, groups)
            self.reset_symmetrical_choices(target)

    @classmethod
    def reset_symmetrical_choices(cls, target: Class):
        """Mark symmetrical choices as sequences.

        Args:
            target: The target class instance
        """
        for attr in target.attrs:
            restriction = get_restriction_choice(attr.restrictions)
            if restriction and len(restriction.paths) > 1:
                paths = restriction.paths
                for index in range(len(paths)):
                    path = paths[index]
                    if path[3] > 1:  # max_occur > 1
                        cls.reset_effective_choice(paths, index, path[3])

    @classmethod
    def reset_effective_choice(cls, paths: list[tuple[str, int, int, int]],
                              index: int, max_occur: int):
        """Update an attr path to resemble a repeatable sequence.

        Args:
            paths: The paths of an attr
            index: The sequence index
            max_occur: The new max occurrences
        """
        if index < len(paths):
            path = list(paths[index])
            path[3] = max_occur  # Update max_occur
            paths[index] = tuple(path)

    @classmethod
    def merge_attrs(cls, target: Class, groups: list[list[int]]) -> list[Attr]:
        """Merge same name/tag/namespace attrs.

        Args:
            target: The target class
            groups: The list of connected attr indexes

        Returns:
            The final list of target class attrs
        """
        result = []
        for group in groups:
            if not group:
                continue

            # Get the first attr as base
            base_attr = target.attrs[group[0]]
            if len(group) > 1:
                # Merge restrictions from other attrs in group
                for idx in group[1:]:
                    other_attr = target.attrs[idx]
                    base_attr.restrictions.update(other_attr.restrictions)
            result.append(base_attr)

        return result

    @classmethod
    def group_repeating_attrs(cls, target: Class) -> list[list[int]]:
        """Create a list of indexes of the same attrs.

        Example: [
            [0, 1 ,2],
            [3, 4, 6],
            [5,]
        ]

        Args:
            target: The target class instance

        Returns:
            The list of indexes
        """
        groups = []
        used_indexes = set()
        attrs = target.attrs

        for i, attr in enumerate(attrs):
            if i in used_indexes:
                continue

            group = [i]
            used_indexes.add(i)
            
            # Find all attributes with same name/tag/namespace
            for j in range(i + 1, len(attrs)):
                if (j not in used_indexes and 
                    attrs[j].name == attr.name and 
                    attrs[j].tag == attr.tag and 
                    attrs[j].namespace == attr.namespace):
                    group.append(j)
                    used_indexes.add(j)
            
            groups.append(group)

        return groups
