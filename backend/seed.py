"""초기 데이터. contracts/seed_data.json을 Seed 계약으로 검증해 사용한다."""
from . import contracts

# 4차시 공개 대상은 B모둠의 2번 개요뿐이다.
PUBLIC_OUTLINE_IDS = {2}
STUDENT_TEAM_ID = 1


def load_seed() -> dict:
    seed = contracts.load_json("seed_data.json")
    contracts.check("Seed", seed)
    return seed
