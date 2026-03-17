import pprint
import toml
import tomlkit
import argparse


parser = argparse.ArgumentParser(description="Process some pyproject.toml paths.")
parser.add_argument("paths", type=str, nargs="+", help="Paths to pyproject.toml files")


def gte_version(version1: str, version2: str) -> bool:
    version1_parts = tuple(int(part) for part in version1.split("."))
    version2_parts = tuple(int(part) for part in version2.split("."))

    return version1_parts >= version2_parts


def read_pyproject_toml(path: str, section: str):
    with open(path, "r") as f:
        pyproject_data = toml.load(f)

    return pyproject_data.get(section, {})


def write_pyproject_dependencies(
    path: str,
    dependencies: list[str],
    optional_dependencies: dict[str, list[str]],
) -> None:
    """Update dependency sections while preserving TOML formatting.

    Args:
        path: Path to the pyproject.toml file.
        dependencies: Updated project dependency list.
        optional_dependencies: Updated optional dependency groups.
    """

    with open(path, "r", encoding="utf-8") as f:
        toml_document = tomlkit.parse(f.read())

    project_section = toml_document.get("project")
    if project_section is None:
        raise KeyError(f"Section 'project' not found in {path}")

    project_section["dependencies"] = dependencies
    project_section["optional-dependencies"] = optional_dependencies

    with open(path, "w", encoding="utf-8") as f:
        f.write(tomlkit.dumps(toml_document))


def get_package_name_and_version(dependency: str) -> tuple[str, str | None]:

    if "@" in dependency:
        name, version = dependency.split("@", 1)
        return name.strip(), version.strip()
    elif "==" in dependency:
        name, version = dependency.split("==", 1)
        return name.strip(), version.strip()
    elif ">=" in dependency:
        name, version = dependency.split(">=", 1)
        return name.strip(), version.strip()
    elif "<=" in dependency:
        name, version = dependency.split("<=", 1)
        return name.strip(), version.strip()
    else:
        return dependency.strip(), None


current_deps: dict[str, str | None] = dict()
current_lint_deps: dict[str, str | None] = dict()
current_test_deps: dict[str, str | None] = dict()
python_version: str | None = None


def sort_deps(deps: dict[str, str | None]) -> dict[str, str | None]:
    return dict(sorted(deps.items(), key=lambda item: item[0].casefold()))


def read_dependencies_from_paths(
    paths: list[str],
) -> dict[str, dict[str, str | None] | str | None]:
    all_deps = {
        "current_deps": dict(),
        "current_lint_deps": dict(),
        "current_test_deps": dict(),
        "python_version": None,
    }
    for path in paths:
        print(f"Reading {path}...")
        dependencies = read_pyproject_toml(path, "project").get("dependencies", [])
        optional_dependencies = read_pyproject_toml(path, "project").get(
            "optional-dependencies", {}
        )
        current_py_version = read_pyproject_toml(path, "project").get(
            "requires-python", None
        )

        current_py_version = (
            current_py_version.replace(">", "").replace("=", "").strip()
            if current_py_version is not None
            else None
        )

        if all_deps["python_version"] is None:
            all_deps["python_version"] = current_py_version
        else:
            if current_py_version is not None and gte_version(
                current_py_version, all_deps["python_version"]
            ):
                all_deps["python_version"] = current_py_version

        for dep in dependencies:
            name, version = get_package_name_and_version(dep)
            if name not in all_deps["current_deps"]:
                all_deps["current_deps"][name] = version
            else:
                if (
                    version is not None
                    and all_deps["current_deps"][name] is not None
                    and gte_version(version, all_deps["current_deps"][name])
                ):
                    all_deps["current_deps"][name] = version

        for dep in optional_dependencies.get("lint", []):
            name, version = get_package_name_and_version(dep)
            if name not in all_deps["current_lint_deps"]:
                all_deps["current_lint_deps"][name] = version
            else:
                if (
                    version is not None
                    and all_deps["current_lint_deps"][name] is not None
                    and gte_version(version, all_deps["current_lint_deps"][name])
                ):
                    all_deps["current_lint_deps"][name] = version

        for dep in optional_dependencies.get("test", []):
            name, version = get_package_name_and_version(dep)
            if name not in all_deps["current_test_deps"]:
                all_deps["current_test_deps"][name] = version
            else:
                if (
                    version is not None
                    and all_deps["current_test_deps"][name] is not None
                    and gte_version(version, all_deps["current_test_deps"][name])
                ):
                    all_deps["current_test_deps"][name] = version

    print("-" * 40)

    for k, v in all_deps.items():
        if isinstance(v, dict):
            all_deps[k] = sort_deps(v)

    return all_deps


def update_pyproject_dependencies(
    paths: list[str],
    current_deps: dict[str, str | None],
    current_lint_deps: dict[str, str | None],
    current_test_deps: dict[str, str | None],
    python_version: str | None,
) -> None:
    for path in paths:
        print(f"Updating {path}...")
        pyproject_data = read_pyproject_toml(path, "project")
        dependencies = pyproject_data.get("dependencies", [])
        optional_dependencies = pyproject_data.get("optional-dependencies", {})

        updated_dependencies = []
        for dep in dependencies:
            name, _ = get_package_name_and_version(dep)
            if name in current_deps and current_deps[name] is not None:
                updated_dependencies.append(f"{name}>={current_deps[name]}")
            else:
                updated_dependencies.append(dep)

        updated_optional_dependencies = {}
        for key, deps in optional_dependencies.items():
            updated_optional_dependencies[key] = []
            for dep in deps:
                name, _ = get_package_name_and_version(dep)
                if (
                    key == "lint"
                    and name in current_lint_deps
                    and current_lint_deps[name] is not None
                ):
                    updated_optional_dependencies[key].append(
                        f"{name}>={current_lint_deps[name]}"
                    )
                elif (
                    key == "test"
                    and name in current_test_deps
                    and current_test_deps[name] is not None
                ):
                    updated_optional_dependencies[key].append(
                        f"{name}>={current_test_deps[name]}"
                    )
                else:
                    updated_optional_dependencies[key].append(dep)

        if python_version is not None:
            pyproject_data["requires-python"] = f">={python_version}"

        write_pyproject_dependencies(
            path=path,
            dependencies=updated_dependencies,
            optional_dependencies=updated_optional_dependencies,
        )


if __name__ == "__main__":
    args = parser.parse_args()
    paths = args.paths

    all_deps = read_dependencies_from_paths(paths)

    pprint.pprint(all_deps, sort_dicts=False)

    update_pyproject_dependencies(paths=paths, **all_deps)
