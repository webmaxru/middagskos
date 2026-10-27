import os
import sys
from pathlib import Path

API = Path(__file__).resolve().parents[1]
ROT = API.parent
# Kjernepakken ligger i repoets rot lokalt og i CI; i Azure kopieres den inn i api/.
for sti in (str(API), str(ROT)):
    if sti not in sys.path:
        sys.path.insert(0, sti)

os.environ.setdefault("MIDDAGSKOS_KI_LEVERANDOR", "mock")
