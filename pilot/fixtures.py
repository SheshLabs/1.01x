"""Original, synthetic Python projects. Nothing here is sourced from a user repository.

Each row defines a one-function module. A tuple of inputs denotes several arguments.
The first example is public, the other four are kept out of both repair prompts.
Gold outputs are written explicitly for each version of the contract.
"""
from dataclasses import dataclass


@dataclass(frozen=True)
class Case:
    project: str
    signature: str
    broken: str
    candidates: tuple
    inputs: tuple
    initial: tuple
    revised: tuple

    @property
    def name(self):
        return self.signature.split("(")[0]

    @property
    def ident(self):
        return self.project + "/" + self.name

    def source(self, expression):
        if expression not in (*self.candidates, self.broken):
            raise ValueError("Unrecognised patch")
        return f"def {self.signature}:\n    return {expression}\n"


CASES = (
    Case("parcel", "boxes(items)", "items",
         ("items // 4", "(items + 3) // 4", "items // 5", "(items + 4) // 5", "1 + items // 4", "items // 3"),
         (6, 0, 5, 9, 16),
         ("Use the fewest boxes for nonnegative items. Capacity is 4 items per box.", (2, 0, 2, 3, 4)),
         ("Use the fewest boxes for nonnegative items. Capacity is 5 items per box.", (2, 0, 1, 2, 4))),
    Case("parcel", "postage(total)", "total",
         ("0 if total >= 50 else 5", "0 if total > 50 else 5", "5 if total >= 50 else 0",
          "max(50 - total, 0)", "max(5 - total, 0)", "0 if total >= 40 else 5"),
         (60, 0, 49, 50, 51),
         ("Shipping is 5 unless total is at least 50. Then it is free.", (0, 5, 5, 0, 0)),
         ("Shipping is 5 unless total is strictly above 50. Then it is free.", (0, 5, 5, 5, 0))),
    Case("parcel", "billable(grams)", "grams + 1",
         ("min(grams, 100)", "max(grams, 100)", "max(grams, 250)", "grams", "max(grams, 1)", "max(grams, 500)"),
         (500, 0, 50, 200, 260),
         ("Bill for the actual weight in grams with a minimum of 100.", (500, 100, 100, 200, 260)),
         ("Bill for the actual weight in grams with a minimum of 250.", (500, 250, 250, 250, 260))),
    Case("parcel", "oversize(w, h)", "False",
         ("w > 40 or h > 40", "w >= 40 or h >= 40", "w > 40 and h > 40", "w + h > 40", "w >= 40", "w > 40"),
         ((45, 20), (20, 40), (39, 39), (20, 45), (40, 40)),
         ("Either dimension strictly over 40 makes a parcel oversize.", (True, False, False, True, False)),
         ("Either dimension of 40 or more makes a parcel oversize.", (True, True, False, True, True))),

    Case("clock", "elapsed(start, end)", "end + start",
         ("end - start", "abs(end - start)", "(end - start) % 24", "(end - start) % 12",
          "max(end - start, 0)", "(end - start) % 48"),
         ((2, 6), (22, 3), (4, 4), (20, 19), (1, 18)),
         ("Return elapsed hours on a 24-hour clock, wrapping overnight. Equal times mean zero.", (4, 5, 0, 23, 17)),
         ("Return hours on the same day. If end precedes start, return zero.", (4, 0, 0, 0, 17))),
    Case("clock", "late(minutes)", "True",
         ("minutes > 5", "minutes >= 5", "minutes > 0", "minutes < 5", "minutes >= 10", "minutes > 10"),
         (3, 0, 5, 6, 20),
         ("Arrival is late only after five minutes of grace.", (False, False, False, True, True)),
         ("Arrival is late at five minutes or more.", (False, False, True, True, True))),
    Case("clock", "in_shift(hour)", "hour < 9",
         ("9 <= hour <= 17", "9 <= hour < 17", "9 < hour < 17", "hour >= 9", "hour <= 17", "9 < hour <= 17"),
         (12, 8, 9, 17, 18),
         ("A shift includes both 9 and 17 and all hours in between.", (True, False, True, True, False)),
         ("A shift starts at 9 inclusive and ends at 17 exclusive.", (True, False, True, False, False))),
    Case("clock", "minutes_left(used)", "used",
         ("60 - used", "max(0, 60 - used)", "abs(60 - used)", "max(0, used - 60)", "(60 - used) % 60", "used - 60"),
         (20, 0, 59, 60, 75),
         ("Return the unused portion of 60 minutes. Clamp a deficit to zero.", (40, 60, 1, 0, 0)),
         ("Return the unused portion of 60 minutes. Show deficits as negative minutes.", (40, 60, 1, 0, -15))),

    Case("stock", "reserve(stock, order)", "stock + order",
         ("min(stock, order)", "max(stock, order)", "order if stock >= order else 0",
          "order", "stock", "stock - order"),
         ((9, 3), (2, 6), (4, 4), (0, 1), (8, 7)),
         ("Reserve as much of the order as the nonnegative stock permits. Partial fills are allowed.", (3, 2, 4, 0, 7)),
         ("Reserve the entire order or zero. Partial fills are forbidden.", (3, 0, 4, 0, 7))),
    Case("stock", "packs(units, size)", "units * size",
         ("units // size", "(units + size - 1) // size", "units % size", "units // size + 1",
          "size // max(1, units)", "(units + 1) // size"),
         ((12, 4), (0, 3), (3, 4), (10, 3), (9, 3)),
         ("Count complete packs of the given size. Ignore leftovers.", (3, 0, 0, 3, 3)),
         ("Count all packs needed. A partial pack counts as one.", (3, 0, 1, 4, 3))),
    Case("stock", "priority(on_hand, incoming)", "on_hand - incoming > 6",
         ("on_hand < 6", "on_hand + incoming < 6", "on_hand <= 6", "on_hand + incoming <= 6",
          "incoming < 6", "on_hand - incoming < 6"),
         ((2, 1), (4, 3), (6, 0), (7, 2), (4, 2)),
         ("Priority is true if on-hand stock is below 6, ignoring incoming units.", (True, True, False, False, True)),
         ("Priority is true if total on-hand and incoming stock is below 6.", (True, False, False, False, False))),
    Case("stock", "full_bins(a, b)", "a + b",
         ("(a + b) // 10", "a // 10 + b // 10", "max(a, b) // 10", "(a + b + 9) // 10",
          "min(a, b) // 10", "a // 10 + (b + 9) // 10"),
         ((10, 10), (5, 5), (15, 17), (21, 0), (0, 9)),
         ("One bin holds 10 units. Count full bins after pooling the two stocks.", (2, 1, 3, 2, 0)),
         ("One bin holds 10 units. Count full bins for each stock separately, then sum.", (2, 0, 2, 2, 0))),

    Case("labels", "slug(text)", "text.upper()",
         ("text.lower()", "text.strip().lower()", "text.lower().replace(' ', '-')",
          "text.strip().lower().replace(' ', '-')", "text.lstrip().lower()", "text.strip()"),
         ("Red", " Red ", "A B", "  X Y", "Z"),
         ("Trim outer whitespace and lowercase. Preserve spaces between words.", ("red", "red", "a b", "x y", "z")),
         ("Trim outer whitespace and lowercase. Replace each remaining space with a hyphen.", ("red", "red", "a-b", "x-y", "z"))),
    Case("labels", "short(text)", "text + text",
         ("text[:3]", "text[-3:]", "text[:4]", "text[-4:]", "text", "text.strip()[:3]"),
         ("abc", "abcdef", "a", "x123", " Go "),
         ("Show at most three characters, taken from the start.", ("abc", "abc", "a", "x12", " Go")),
         ("Show at most three characters, taken from the end.", ("abc", "def", "a", "123", "Go "))),
    Case("labels", "suffix(name)", "name + '.'",
         ("name.split('.')[-1]", "name.split('.')[-1].lower()", "name.split('.')[0]",
          "name.split('.')[1]", "name[-3:]", "name[-3:].lower()"),
         ("note.txt", "a.TXT", "a.b.Md", "demo.py", "a."),
         ("For a dotted filename take everything after the final dot with original case.", ("txt", "TXT", "Md", "py", "")),
         ("For a dotted filename take everything after the final dot and lowercase it.", ("txt", "txt", "md", "py", ""))),
    Case("labels", "same(left, right)", "left != right",
         ("left == right", "left.lower() == right.lower()", "left.strip() == right.strip()",
          "left.strip().lower() == right.strip().lower()", "left in right", "len(left) == len(right)"),
         (("ab", "ab"), ("a", "A"), ("b", " b"), ("X", "y"), ("Red", "red")),
         ("Compare ASCII labels exactly, including case and spaces.", (True, False, False, False, False)),
         ("Compare ASCII labels ignoring case but preserving spaces.", (True, True, False, False, True))),
)
