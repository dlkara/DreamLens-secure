import json

import faiss
import numpy as np
from django.conf import settings
from django.core.management.base import BaseCommand, CommandError

from dreamlens_core.ai import AIError, embed
from dreamlens_core.dream_data import INDEX_PATH, METADATA_PATH, SOURCE_PATH

BATCH_SIZE = 500


class Command(BaseCommand):
    help = "data/dream.json으로 꿈 사전 데이터와 유사 꿈 검색 색인을 만든다. (OpenAI 임베딩 비용 발생)"

    def handle(self, *args, **options):
        if settings.DEMO_MODE:
            # 데모 모드에서 만들면 실제 색인 파일을 예시 데이터로 덮어쓰게 된다.
            raise CommandError("데모 모드에서는 실행할 수 없습니다.")
        try:
            source = json.loads(SOURCE_PATH.read_text(encoding='utf-8'))
        except (OSError, ValueError) as e:
            raise CommandError(f"{SOURCE_PATH}를 읽을 수 없습니다: {e}")

        metadata = []
        for main_category, subcategories in source.items():
            for sub_category, dreams in subcategories.items():
                for item in dreams if isinstance(dreams, list) else []:
                    dream = item.get('꿈', '').replace('"', '').strip()
                    interpretation = item.get('해몽', '').strip()
                    if dream and interpretation:
                        metadata.append({
                            '대분류': main_category.replace('"', '').strip(), '소분류': sub_category,
                            '꿈': dream, '해몽': interpretation,
                        })
        if not metadata:
            raise CommandError("색인을 만들 꿈 데이터가 없습니다.")

        documents = ["\n".join(f"{key}: {value}" for key, value in item.items()) for item in metadata]
        vectors = []
        for start in range(0, len(documents), BATCH_SIZE):
            try:
                vectors.append(embed(documents[start:start + BATCH_SIZE]))
            except AIError as e:
                raise CommandError(f"{e}: {e.__cause__}")
            self.stdout.write(f"{min(start + BATCH_SIZE, len(documents))}/{len(documents)}")

        vectors = np.concatenate(vectors)
        index = faiss.IndexFlatL2(vectors.shape[1])
        index.add(vectors)

        INDEX_PATH.parent.mkdir(exist_ok=True)
        faiss.write_index(index, str(INDEX_PATH))
        METADATA_PATH.write_text(json.dumps(metadata, ensure_ascii=False, indent=2), encoding='utf-8')
        self.stdout.write(self.style.SUCCESS(f"꿈 {len(metadata)}개의 색인을 만들었습니다."))
