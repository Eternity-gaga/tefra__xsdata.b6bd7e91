import sys
from typing import Optional

from xsdata.codegen.mixins import RelativeHandlerInterface
from xsdata.codegen.models import Attr, Class, get_slug
from xsdata.codegen.utils import ClassUtils
from xsdata.logger import logger
from xsdata.utils import collections


class ValidateAttributesOverrides(RelativeHandlerInterface):
    """Validate override and restricted attributes."""
    __slots__ = ()

    def process(self, target: Class) -> None:
        """Process entrypoint for classes.

        - Validate override attrs
        - Add restricted attrs

        Args:
            target: The target class instance
        """
        if not target.parents:
            return

        base_attrs_map = self.base_attrs_map(target)
        explicit_attrs = {get_slug(attr) for attr in target.attrs}
        self.prohibit_parent_attrs(target, explicit_attrs, base_attrs_map)
        self.validate_attrs(target, base_attrs_map)

    @classmethod
    def prohibit_parent_attrs(cls, target: Class, explicit_attrs: set[str],
                            base_attrs_map: dict[str, list[Attr]]):
        """Prepend prohibited parent attrs to the target class.

        Prepend the parent prohibited attrs and reset their
        types and default values in order to avoid conflicts
        later.

        Args:
            target: The target class instance
            explicit_attrs: The list of explicit attrs in the class
            base_attrs_map: A mapping of qualified names to lists of parent attrs
        """
        prohibited = []
        for slug, attrs in base_attrs_map.items():
            if slug in explicit_attrs:
                continue

            for attr in attrs:
                if attr.restrictions.prohibited:
                    new_attr = attr.clone()
                    new_attr.types = []
                    new_attr.default = None
                    prohibited.append(new_attr)

        if prohibited:
            target.attrs = prohibited + target.attrs

    @classmethod
    def validate_attrs(cls, target: Class, base_attrs_map: dict[str, list[Attr]]):
        """Validate overriding attrs.

        Cases:
            - Overriding attr, either remove it or update parent attr
            - Duplicate names, resolve conflicts
            - Remove prohibited attrs.

        Args:
            target: The target class instance
            base_attrs_map: A mapping of qualified names to lists of parent attrs
        """
        for slug, parent_attrs in base_attrs_map.items():
            for child_attr in target.attrs:
                if get_slug(child_attr) != slug:
                    continue

                for parent_attr in parent_attrs:
                    if child_attr.restrictions.prohibited:
                        cls.remove_attribute(target, child_attr)
                    elif cls.overrides(child_attr, parent_attr):
                        cls.validate_override(target, child_attr, parent_attr)
                    else:
                        cls.resolve_conflict(child_attr, parent_attr)

    @classmethod
    def overrides(cls, a: Attr, b: Attr) -> bool:
        """Override attrs must belong to the same xml type and namespace.

        Args:
            a: The first attr
            b: The second attr

        Returns:
            The bool result.
        """
        return (a.namespace == b.namespace and
                a.tag == b.tag and
                a.is_attribute == b.is_attribute)

    def base_attrs_map(self, target: Class) -> dict[str, list[Attr]]:
        """Create a mapping of qualified names to lists of parent attrs.

        Args:
            target: The target class instance

        Returns:
            A mapping of qualified names to lists of parent attrs.
        """
        result = collections.defaultdict(list)
        for parent in target.parents:
            for attr in parent.attrs:
                result[get_slug(attr)].append(attr)
        return result

    @classmethod
    def validate_override(cls, target: Class, child_attr: Attr, parent_attr: Attr):
        """Validate the override will not break mypy type checking.

        - Ignore wildcard attrs.
        - If child is a list and parent isn't convert parent to list
        - If restrictions are the same we can safely remove override attr

        Args:
            target: The target class instance
            child_attr: The child attr
            parent_attr: The parent attr
        """
        if child_attr.is_wildcard:
            return

        if (child_attr.restrictions.sequence == parent_attr.restrictions.sequence and
                child_attr.restrictions.path == parent_attr.restrictions.path and
                _bool_eq(child_attr.restrictions.nillable, parent_attr.restrictions.nillable)):
            cls.remove_attribute(target, child_attr)
        elif child_attr.is_list and not parent_attr.is_list:
            parent_attr.restrictions.max_occurs = "unbounded"

    @classmethod
    def remove_attribute(cls, target: Class, attr: Attr):
        """Safely remove attr.

        The search is done with the reference id for safety,
        of removing attrs with same name. If the attr has
        a forward reference, the inner class will also be removed
        if it's unused!

        Args:
            target: The target class instance
            attr: The attr to remove
        """
        for index, target_attr in enumerate(target.attrs):
            if target_attr.ref == attr.ref:
                target.attrs.pop(index)
                ClassUtils.remove_unused_inner(target, attr)
                break

    @classmethod
    def resolve_conflict(cls, child_attr: Attr, parent_attr: Attr):
        """Rename the child or parent attr.

        Args:
            child_attr: The child attr instance
            parent_attr: The parent attr instance
        """
        if child_attr.is_attribute:
            child_attr.name = f"{child_attr.name}_attr"
        else:
            parent_attr.name = f"{parent_attr.name}_value"


def _bool_eq(a: Optional[bool], b: Optional[bool]) -> bool:
    return bool(a) is bool(b)
