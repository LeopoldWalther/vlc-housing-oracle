"""The versions of Silver's rules, in a module of their own so the labeller can read them too.

``src.silver.rebuild`` imports the labeller's stored answers, so the labeller cannot import the
rebuild without a cycle.
"""

TRANSFORMATION_VERSION = "silver-v1"
REDACTION_VERSION = "r2"
