\
import re
from typing import List

def any_match(patterns: List[str], text: str) -> bool:
    for pat in patterns:
        if re.search(pat, text or "", flags=re.IGNORECASE):
            return True
    return False
