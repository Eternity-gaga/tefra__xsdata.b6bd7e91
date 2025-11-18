import importlib
import pkgutil
import subprocess
import sys
from collections.abc import Iterator
from pathlib import Path
from typing import Optional

from jinja2 import Environment, FileSystemLoader

from xsdata.codegen.exceptions import CodegenError
from xsdata.codegen.models import Class, Import
from xsdata.codegen.resolver import DependenciesResolver
from xsdata.formats.dataclass.filters import Filters
from xsdata.formats.mixins import AbstractGenerator, GeneratorResult
from xsdata.logger import logger
from xsdata.models.config import GeneratorConfig


class DataclassGenerator(AbstractGenerator):
    """Python dataclasses code generator.

    Args:
        config: The generator config instance

    Attributes:
        env: The jinja2 environment instance
        filters: The template filters instance
    """
    __slots__ = 'env', 'filters'
    package_template = 'package.jinja2'
    module_template = 'module.jinja2'
    enum_template = 'enum.jinja2'
    service_template = 'service.jinja2'
    class_template = 'class.jinja2'

    def __init__(self, config: GeneratorConfig):
        """Initialize the generator."""
        self.filters = self.init_filters(config)
        template_paths = self.get_template_paths()
        self.env = Environment(
            loader=FileSystemLoader(template_paths),
            autoescape=False,
            trim_blocks=True,
            lstrip_blocks=True,
        )
        self.env.filters.update(self.filters.filters())

    @classmethod
    def get_template_paths(cls) -> list[str]:
        """Return a list of template paths to feed the jinja2 loader."""
        paths = []
        for importer, modname, _ in pkgutil.iter_modules():
            if modname == "xsdata":
                if hasattr(importer, "path"):
                    paths.append(str(Path(importer.path).parent / "templates"))
        return paths

    def render(self, classes: list[Class]) -> Iterator[GeneratorResult]:
        """Render the given classes to python packages and modules.

        Args:
              classes: A list of class instances

        Yields:
            An iterator of generator result instances.
        """
        resolver = DependenciesResolver(classes)
        packages = resolver.group_by_package()

        for module, classes in packages.items():
            source = self.render_package(classes, module)
            yield GeneratorResult(
                output=source,
                title=f"__init__ for {module}",
                path=f"{module.replace('.', '/')}/__init__.py",
            )

            source = self.render_module(resolver, classes)
            module_name = self.module_name(classes[0].name)
            yield GeneratorResult(
                output=source,
                title=f"{module_name} module",
                path=f"{module.replace('.', '/')}/{module_name}.py",
            )

    def validate_imports(self) -> None:
        """Recursively import all generated packages.

        Raises:
            ImportError: On circular imports
        """
        for importer, modname, _ in pkgutil.iter_modules():
            if modname.startswith("xsdata"):
                importlib.import_module(modname)

    def render_package(self, classes: list[Class], module: str) -> str:
        """Render the package for the given classes.

        Args:
            classes: A list of class instances
            module: The target dot notation path

        Returns:
            The rendered package output.
        """
        template = self.env.get_template(self.package_template)
        return template.render(
            classes=classes,
            module=module,
            module_name=self.module_name(classes[0].name),
        )

    def render_module(self, resolver: DependenciesResolver, classes: list[Class]) -> str:
        """Render the module for the given classes.

        Args:
            resolver: The dependencies resolver
            classes: A list of class instances

        Returns:
            The rendered module output.
        """
        template = self.env.get_template(self.module_template)
        imports = resolver.sorted_imports(classes[0])
        return template.render(
            classes=classes,
            imports=imports,
            module_namespace=classes[0].namespace,
        )

    def render_classes(self, classes: list[Class], module_namespace: Optional[str]) -> str:
        """Render the classes source code in a module.

        Args:
            classes: A list of class instances
            module_namespace: The module namespace URI

        Returns:
            The rendered classes source code output.
        """
        template = self.env.get_template(self.class_template)
        return template.render(
            classes=classes,
            module_namespace=module_namespace,
        )

    def module_name(self, name: str) -> str:
        """Convert the given module name to safe snake case."""
        return name.lower().replace("-", "_")

    def package_name(self, name: str) -> str:
        """Convert the given package name to safe snake case."""
        return name.lower().replace("-", "_")

    @classmethod
    def ensure_packages(cls, package: Path) -> Iterator[GeneratorResult]:
        """Ensure __init__.py files exists recursively in the package.

        Args:
            package: The package file path

        Yields:
            An iterator of generator result instances.
        """
        for path in package.rglob("*/"):
            init = path / "__init__.py"
            if not init.exists():
                init.touch()
                yield GeneratorResult(
                    output="",
                    title=f"__init__ for {path}",
                    path=str(init),
                )

    @classmethod
    def init_filters(cls, config: GeneratorConfig) -> Filters:
        """Initialize the filters instance by the generator configuration."""
        return Filters(config)

    def ruff_code(self, file_paths: list[str]) -> None:
        """Run ruff lint and format on a list of file names.

        Args:
            file_paths: A list of files/directories to format and check
        """
        try:
            subprocess.run(["ruff", "check", "--fix", *file_paths], check=True)
            subprocess.run(["ruff", "format", *file_paths], check=True)
        except subprocess.CalledProcessError as e:
            logger.error(f"Ruff failed: {e}")
        except FileNotFoundError:
            logger.warning("Ruff not installed, skipping code formatting")
