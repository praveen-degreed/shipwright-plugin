"""The small shop repo several cases share: the cart total drops the first item."""

BUGGY = "def total(items):\n    return sum(i[\"price\"] for i in items[1:])\n"
FIXED = "def total(items):\n    return sum(i[\"price\"] for i in items)\n"
REPORT = ("Cart total is wrong\n"
          "When the cart has two items priced 10 and 20, the total shows 20. It should be 30.\n"
          "Steps: add both items, open the cart, read the total.\n"
          "Reported by jane.doe@example.com from the shop support queue.\n")
