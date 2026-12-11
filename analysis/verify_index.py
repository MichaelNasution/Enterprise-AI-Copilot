"""Verifikasi indeks persisten dan keputusan antarmuka publik dari akar proyek."""
import csv
import json
import sys
from collections import Counter
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[1]
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from src.retriever import get_default_retriever, query_knowledge_base


def main():
    rows = [json.loads(line) for line in Path("data/chunks/chunks.jsonl").read_text("utf8").splitlines()]
    retriever = get_default_retriever()
    collection = retriever.collection
    assert {r["id"] for r in rows} == set(collection.get(include=[])["ids"])
    print(collection.name, collection.count(), len(collection.peek(1)["embeddings"][0]), collection.metadata)
    print(Counter(r["metadata"]["source_type"] for r in rows))
    print(len({r["metadata"]["doc_id"] for r in rows if r["metadata"]["source_type"] == "dokumen"}))
    with open("analysis/retrieval_benchmark_rerun.csv", encoding="utf8") as benchmark_file:
        cases = [
            (
                r["kueri"],
                "OOD" if r["query_id"] == "Q5_OOD" else "bisnis",
                {"kategori": "standar_layanan"} if r["query_id"] == "Q3_FILTER" else None,
            )
            for r in csv.DictReader(benchmark_file)
        ]
    cases += [
        (q, label, None)
        for label, queries in [
            (
                "bisnis",
                [
                    "Di mana bisa bermalam?",
                    "Berapa ongkos masuk?",
                    "Penginapan yang bersih",
                    "Fasilitas untuk tamu",
                    "Ongkos masuk tempat rekreasi",
                    "Tempat bermalam untuk keluarga",
                ],
            ),
            (
                "OOD",
                [
                    "Cara membuat pasta karbonara",
                    "Orbit planet Saturnus",
                    "Cara menghitung bunga deposito",
                ],
            ),
        ]
        for q in queries
    ]
    with open("analysis/threshold_rerun.csv", "w", newline="", encoding="utf8") as f:
        w = csv.writer(f)
        w.writerow(["kueri", "kelas", "chunk", "kategori", "cosine", "ambang", "keputusan"])
        for q, label, filt in cases:
            hit = retriever.search(q, where_filter=filt)[0]
            result = query_knowledge_base(q, where_filter=filt)
            w.writerow([
                q,
                label,
                hit["id"],
                hit["metadata"].get("kategori"),
                round(hit["similarity"], 4),
                retriever.threshold,
                "terima" if isinstance(result, list) else "tolak",
            ])


if __name__ == "__main__":
    main()
