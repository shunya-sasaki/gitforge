"""Helpers for generating field aliases of data models."""


def to_camel(name: str) -> str:
    """Convert a snake_case name into camelCase.

    Args:
        name (str): The snake_case name.

    Returns:
        str: The camelCase name.

    """
    head, *tail = name.split("_")
    return head + "".join(word.capitalize() for word in tail)
