# Prompt templates

Each `*.md` file is a versioned prompt: the first line carries the version, `{placeholders}` are
filled by `load_prompt(name, **values)`. Update the version line whenever wording changes, keep
placeholders documented in the template, and add a test for behaviour that matters. Prompts are
packaged with the wheel (`[tool.setuptools.package-data]`).
