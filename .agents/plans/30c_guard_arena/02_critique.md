The raw metadata retains indentation that the parser intentionally
collapses. A second read needs a text equality check. Reject invalid
frontmatter for that spelling alone. A nested fence exposes a display
equation downstream, so suppress it at the projected span type.
