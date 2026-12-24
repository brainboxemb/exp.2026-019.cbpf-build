"""
---
kind: implementation
component: yaml-loader
purpose: "Provide a safe YAML loader for job requests and documentation, rejecting duplicate or non-string mapping keys."
context:
  architecture: ci/docs/architecture/job.md
---
"""

import yaml


class UniqueLoader(yaml.SafeLoader):
    """Use PyYAML's safe constructors, rejecting duplicate mapping keys."""


def _mapping(loader, node):
    result = {}
    for key_node, value_node in node.value:
        key = loader.construct_object(key_node)
        if not isinstance(key, str) or key in result:
            raise ValueError("YAML mapping keys must be unique strings")
        result[key] = loader.construct_object(value_node)
    return result


UniqueLoader.add_constructor("tag:yaml.org,2002:map", _mapping)
