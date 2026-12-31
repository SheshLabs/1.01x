"""Anchored patch selection. Every candidate applies the same surrounding upstream hunk.
One varying span takes the exact upstream text or one of two authored alternatives.
No arbitrary generated code runs. Explanations do not contain hidden cases.
"""
from projects import TASKS,grab

ITEMS = {
"cf2cbe2": (
'Strict < and > specifiers must recognise prereleases in the bound. Preserve exclusion semantics for !=.',
'if operator in ["==", ">=", "<=", "~=", "===", ">", "<"]:',
'if operator in ["==", ">=", "<=", "~=", "===", ">", "<", "!="]:',
'if operator in ["==", ">=", "<=", "~=", "===", ">"]:'),

"524b701": (
'Wrap invalid versions in the filename-specific exception. This branch parses a source distribution, and the wheel branch already catches InvalidVersion.',
'raise InvalidSdistFilename(\n            f"Invalid sdist filename (invalid version): {filename}"',
'raise InvalidWheelFilename(\n            f"Invalid sdist filename (invalid version): {filename}"',
'raise InvalidVersion(\n            f"Invalid sdist filename (invalid version): {filename}"'),

"55584fb": (
'After parsing a marker expression reject any trailing junk, including text after a closing parenthesis. Tokenizer.check returns a boolean, expect raises if missing.',
'tokenizer.expect("END", expected="end of marker expression")',
'tokenizer.check("END")',
'return tokenizer.expect("END", expected="end of marker expression")'),

"5c70ed4": (
'Some callers pass None for extra. Treat that as the empty string. Preserve any explicitly named extra.',
'if current_environment["extra"] is None:',
'if current_environment["extra"] is not None:',
'if "extra" in current_environment:'),

"a79fb3a": (
'Single bytes supplied as floats or numeric strings must use the signed integer singular form without a decimal point.',
'return f"{int(bytes_)} Byte"',
'return f"{int(abs_bytes)} Byte"',
'return int(bytes_)'),

"11e62ee": (
'Truncate fractional bytes toward zero below the unit boundary. Keep GNU and regular labels separate.',
'return f"{int(bytes_)}B" if gnu else f"{int(bytes_)} Bytes"',
'return f"{round(bytes_)}B" if gnu else f"{round(bytes_)} Bytes"',
'return f"{int(bytes_)}B" if gnu else f"{bytes_} Bytes"'),

"e5a3976": (
'For metric formatting compute decimal places from requested precision minus the number of integer digits. Never format with negative decimal places.',
'max(0, precision - (exponent % 3) - 1)',
'max(1, precision - (exponent % 3) - 1)',
'abs(precision - (exponent % 3) - 1)'),

"8705e29": (
'Only round up to the next named scale at its exact ratio. Consecutive powers usually differ by 1000 but the last gap is larger.',
'powers_difference = powers[ordinal_] / powers[ordinal_ - 1]',
'powers_difference = powers[ordinal_] - powers[ordinal_ - 1]',
'powers_difference = powers[ordinal_ - 1] / powers[ordinal_]'),

"ac6a2ac": (
'After switching to the subcommand context keep the protected command tokens and remaining arguments for deeper shell completion.',
'ctx = sub_ctx\n                        args = ctx._protected_args + ctx.args',
'ctx = sub_ctx\n                        args = ctx.args',
'ctx = sub_ctx\n                        args = tuple(ctx._protected_args + ctx.args)'),

"4fd2fea": (
'Infer the inverse of the default only for flags with no explicit flag_value. This must work with an explicit type too.',
'if is_flag and flag_value is None:',
'if is_flag and type is None and flag_value is None:',
'if flag_value is None:'),

"bf1e8be": (
'Show the correct help flag when the default is overridden via default_map. Select the option from the effective default in this context.',
'(self.opts if default_value else self.secondary_opts)[0]',
'(self.opts if self.default is True else self.secondary_opts)[0]',
'(self.secondary_opts if default_value else self.opts)[0]'),

"61f8101": (
'Show an empty string default as a pair of double quotes in help. Keep other falsy defaults such as integer zero intact.',
'elif default_value == "":',
'elif not default_value:',
'elif default_value is None:'),

"16b3830": (
'Table.add_row implicitly creates columns. Propagate the table highlight setting to each new column.',
'column = Column(_index=index, highlight=self.highlight)',
'column = Column(_index=index, highlight=True)',
'column = Column(_index=index, highlight=not self.highlight)'),

"6055e2d": (
'Only display dataclass fields enabled for repr that actually exist on the object. Some init=False fields can be absent.',
'if field.repr and hasattr(obj, field.name)',
'if field.repr and field.init',
'if field.repr and hasattr(obj, field)'),

"5cb1035": (
'When appending tokens, remove terminal control codes from the text but preserve newlines and tabs.',
'content = strip_control_codes(content)\n            append_text(content)',
'content = content.replace("\\r", "")\n            append_text(content)',
'content = content.strip()\n            append_text(content)'),

"06a7555": (
'During Markdown rendering, do not insert a blank line before inline tokens, including cells next to empty table cells. Keep block-level newlines.',
'if new_line and node_type != "inline":',
'if new_line and node_type == "inline":',
'if new_line and node_type != "table":'),
}

def menu(c):
    issue,original,*alternatives=ITEMS[c]
    t=TASKS[c]
    fixed=grab(t,t["src"]).decode("utf-8")
    if fixed.count(original)!=1:
        raise ValueError((c,fixed.count(original),original))
    left,right=fixed.split(original)
    context=left.splitlines()[-2:] if left[-1:]!="\n" and left.splitlines()[-1].strip() else left.splitlines()[-3:]
    lead="\n".join(context)
    tail="\n".join(right.split("\n")[:3])
    texts=[original,*alternatives]
    choices=[(left+s+right).encode("utf-8") for s in texts]
    assert len(set(choices))==3 and choices[0]==grab(t,t['src'])
    for body in choices: compile(body,t['src'],"exec")
    return issue,lead+"<EDIT>"+tail,texts,choices

if __name__=="__main__":
    for c in TASKS:
        try:print(c,menu(c)[1].strip().replace("\n"," | "))
        except Exception as e:print("ERROR",str(e))
