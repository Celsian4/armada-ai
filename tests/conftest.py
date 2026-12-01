# Register every built-in block and flow module once, before any test snapshots the registries with
# ``registry.isolated()``: a first import inside an isolated block would be undone on exit and never redone.
import armada.rules.blocks  # noqa: F401
import armada.rules.flow  # noqa: F401
