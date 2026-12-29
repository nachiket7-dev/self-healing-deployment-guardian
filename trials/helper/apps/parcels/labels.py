"""Makes the text of a label."""


def label(parcel: dict) -> str:
    lines = [parcel["name"], parcel["street"], f"{parcel['country']}-{parcel['town']}", f"{parcel['kg']} kg"]
    return "\n".join(lines)
