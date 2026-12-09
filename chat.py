import os
import sys
from pathlib import Path

# Setup path
ROOT_DIR = Path(__file__).resolve().parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

# Pastikan HF offline jika di sandbox
os.environ["HF_HUB_OFFLINE"] = "1"
os.environ["TRANSFORMERS_OFFLINE"] = "1"

from src.retriever import get_default_retriever


def main():
    print("=" * 65)
    print("🌊 TOBA COPILOT — INTERAKTIF BASIS PENGETAHUAN (MILESTONE 3)")
    print("Mencakup 12 Regulasi/SOP Resmi & 404 Fakta Destinasi Danau Toba")
    print("Ketik pertanyaan Anda, atau ketik 'q' / 'exit' untuk keluar.")
    print("=" * 65)

    print("\nMemuat modul retriever & basis data ChromaDB...")
    retriever = get_default_retriever()
    print("✅ Siap! Silakan mulai bertanya.\n")

    while True:
        try:
            query = input("Tanya Toba Copilot > ").strip()
        except (KeyboardInterrupt, EOFError):
            print("\nSampai jumpa!")
            break

        if not query:
            continue

        if query.lower() in ["q", "quit", "exit"]:
            print("Terima kasih! Sampai jumpa.")
            break

        # Cari dokumen dengan validasi guardrail
        res = retriever.search_with_guardrail(query=query, top_k=3, threshold=0.55)

        if res["status"] == "rejected":
            print(f"\n🛡️ [Ditolak Guardrail] {res['message']}")
            print("💡 Coba ajukan pertanyaan seputar wisata, aturan, retribusi, atau hotel di Danau Toba.\n")
            continue

        docs = res["results"]
        print(f"\n✅ Ditemukan {len(docs)} dokumen relevan (Top Similarity: {res['similarity']:.4f}):\n")
        for idx, d in enumerate(docs, 1):
            meta = d.get("metadata", {})
            src = meta.get("doc_id", meta.get("source_type", "dokumen"))
            kat = meta.get("kategori", "-")
            snippet = d["dokumen"].replace("\n", " ")
            if len(snippet) > 220:
                snippet = snippet[:220] + "..."

            print(f"  [{idx}] Skor: {d['similarity']:.4f} | Sumber: {src} | Kategori: {kat}")
            print(f"      \"{snippet}\"\n")


if __name__ == "__main__":
    main()

