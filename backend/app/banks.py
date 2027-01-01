"""The five banks."""

BANK_OF_PREFIX = {"BC": "BCB", "DW": "DOEL", "NB": "NEON", "OH": "OHB", "SK": "SKY"}


def bank_of(account: str) -> str:
    return BANK_OF_PREFIX.get(account[:2], "")
