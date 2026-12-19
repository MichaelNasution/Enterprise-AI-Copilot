"""Pembungkus RAG ter-grounding, registri bukti per-permintaan, dan verifikator sitasi (Fase 3)."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any, Literal

from src.guardrails import sanitize_output, wrap_tool_observation
from src.retriever import DEFAULT_THRESHOLD, TobaKnowledgeRetriever, get_default_retriever


_RAG_DOC_TAG_RE = re.compile(r"\[(D\d{2}-c\d+(?:\s*\|[^\]]*)?)\]")
_RAG_DATA_TAG_RE = re.compile(r"\[(R-[0-9a-f]+(?:-p\d+)?(?:\s*\|[^\]]*)?)\]")
_MCP_TAG_RE = re.compile(r"\[(MCP:[^\]]+)\]")
_HEX_ID_TAG_RE = re.compile(r"\[([0-9a-f]{20})\]")
_RUPIAH_AMOUNT_RE = re.compile(
    r"(?i)(?:\bRp\.?\s*(?P<rp_amount>\d[\d.,]*)"
    r"(?:\s*(?P<rp_scale>ribu|juta|miliar))?(?:\s*rupiah)?"
    r"|\b(?P<plain_amount>\d[\d.,]*)"
    r"(?:\s*(?P<plain_scale>ribu|juta|miliar))?\s+rupiah\b)"
)
_PLAIN_AMOUNT_RE = re.compile(r"(?<![\w-])\d[\d.,]*(?![\w])")

_ID_ALT = r"(?:D\d{2}-c\d+|R-[0-9a-f]+(?:-p\d+)?)"
_MULTI_ID_TAG_RE = re.compile(r"\[(" + _ID_ALT + r"(?:\s*[,;]\s*" + _ID_ALT + r")+)\]")

_SENTENCE_SPLIT_RE = re.compile(r"(?<![0-9])(?<!\bNo)(?<!\bKec)(?<!\bKab)(?<=[.!?])\s+")


def _normalize_name_match(value: Any) -> str:
    return " ".join(str(value or "").split()).casefold()


@dataclass(frozen=True)
class EvidenceRecord:
    """Satu entri bukti faktual yang benar-benar diterima pada sesi permintaan saat ini."""

    citation_id: str
    source_kind: Literal["rag_document", "rag_dataset", "mcp_tool"]
    label: str
    excerpt: str
    metadata: dict[str, Any] = field(default_factory=dict)


@dataclass
class CitationAuditResult:
    """Hasil pemeriksaan sitasi deterministik atas jawaban akhir agen."""

    cleaned_answer: str
    raw_citations_found: list[str]
    verified_citations: list[EvidenceRecord]
    phantom_citations: list[str]
    has_phantom_citations: bool
    citation_precision: float
    warnings: list[str] = field(default_factory=list)


def _normalize_mcp_key(raw_tag: str) -> str:
    """Normalkan spasi dan jeda baris pada pemisah ':' serta pipa '|' sitasi MCP."""
    parts = [
        re.sub(
            r"^(MCP)\s*:\s*",
            r"\1:",
            re.sub(r"\s+", " ", part.strip()),
            flags=re.IGNORECASE,
        )
        for part in raw_tag.strip().split("|")
    ]
    return " | ".join(part for part in parts if part)


class EvidenceRegistry:
    """Registri bukti per-permintaan (instance-scoped) untuk memvalidasi seluruh sitasi."""

    def __init__(self) -> None:
        self._records: dict[str, EvidenceRecord] = {}
        self._aliases: dict[str, str] = {}

    def register(
        self,
        record: EvidenceRecord,
        aliases: list[str] | None = None,
    ) -> None:
        """Daftarkan satu bukti kanonik beserta alias pencocokannya."""
        key = record.citation_id.strip()
        self._records[key] = record
        self._aliases[key.lower()] = key
        if key.upper().startswith("MCP:"):
            norm_mcp = _normalize_mcp_key(key)
            self._aliases[norm_mcp.lower()] = key
            self._aliases[norm_mcp.replace(" | ", "|").lower()] = key
        if aliases:
            for alias in aliases:
                alias_clean = alias.strip()
                if not alias_clean:
                    continue
                self._aliases[alias_clean.lower()] = key
                if alias_clean.upper().startswith("MCP:"):
                    norm_alias = _normalize_mcp_key(alias_clean)
                    self._aliases[norm_alias.lower()] = key
                    self._aliases[norm_alias.replace(" | ", "|").lower()] = key

    def register_rag_result(self, rag_result: dict[str, Any]) -> list[EvidenceRecord]:
        """Daftarkan seluruh chunk RAG yang lolos ambang pada respons pencarian."""
        added: list[EvidenceRecord] = []
        for chunk in rag_result.get("chunks", []):
            chunk_id = str(chunk["chunk_id"]).strip()
            doc_id = str(chunk.get("doc_id") or "").strip()
            source_type = chunk.get("source_type")
            kind: Literal["rag_document", "rag_dataset"] = (
                "rag_dataset" if source_type == "dataset" else "rag_document"
            )
            judul = str(chunk.get("judul") or doc_id or chunk_id)
            tahun = chunk.get("tahun")
            label = f"{judul} ({tahun})" if tahun else judul
            record = EvidenceRecord(
                citation_id=chunk_id,
                source_kind=kind,
                label=label,
                excerpt=str(chunk.get("teks") or ""),
                metadata={
                    "doc_id": doc_id,
                    "judul": judul,
                    "tahun": tahun,
                    "status_dokumen": chunk.get("status_dokumen"),
                    "kategori": chunk.get("kategori"),
                    "similarity": chunk.get("similarity"),
                },
            )
            aliases = [chunk_id]
            if doc_id:
                aliases.append(f"{chunk_id} | {doc_id}")
                aliases.append(f"{chunk_id}|{doc_id}")
            self.register(record, aliases=aliases)
            added.append(record)
        return added

    def register_mcp_result(
        self,
        tool_name: str,
        payload: dict[str, Any],
    ) -> list[EvidenceRecord]:
        """Daftarkan bukti terstruktur dari hasil sukses pemanggilan alat FastMCP."""
        if payload.get("status") not in {"ok", "ambigu", "infeasible"}:
            return []

        added: list[EvidenceRecord] = []

        if tool_name == "cek_detail_lokasi" and payload.get("status") == "ok":
            rec = payload.get("record") or {}
            rec_id = str(rec.get("record_id") or "").strip()
            if rec_id:
                evidence = EvidenceRecord(
                    citation_id=f"MCP:cek_detail_lokasi | {rec_id}",
                    source_kind="mcp_tool",
                    label=str(rec.get("nama") or rec_id),
                    excerpt=f"{rec.get('nama')} | tarif={rec.get('tarif_ringkas')} | jam={rec.get('jam_operasional')}",
                    metadata={
                        "tool": tool_name,
                        "record_id": rec_id,
                        "source_sheet": rec.get("source_sheet"),
                        "nama": str(rec.get("nama") or ""),
                    },
                )
                self.register(evidence, aliases=[rec_id])
                added.append(evidence)

            for sec in payload.get("catatan_sheet_terkait") or []:
                sec_id = str(sec.get("record_id") or "").strip()
                if not sec_id:
                    continue
                sec_ev = EvidenceRecord(
                    citation_id=f"MCP:cek_detail_lokasi | {sec_id}",
                    source_kind="mcp_tool",
                    label=f"{rec.get('nama', sec_id)} ({sec.get('source_sheet', 'sheet terkait')})",
                    excerpt=f"jam={sec.get('jam_operasional')} | fasilitas={sec.get('fasilitas')}",
                    metadata={
                        "tool": tool_name,
                        "record_id": sec_id,
                        "source_sheet": sec.get("source_sheet"),
                        "nama": str(rec.get("nama") or ""),
                    },
                )
                self.register(sec_ev, aliases=[sec_id])
                added.append(sec_ev)

        elif tool_name == "cari_katalog_wisata" and payload.get("status") == "ok":
            agg = EvidenceRecord(
                citation_id="MCP:cari_katalog_wisata",
                source_kind="mcp_tool",
                label=f"Katalog {payload.get('filter', {}).get('kategori', '')}".strip(),
                excerpt=f"total_matching={payload.get('total_matching')}, returned={payload.get('returned_count')}",
                metadata={"tool": tool_name, "filter": payload.get("filter")},
            )
            self.register(agg)
            added.append(agg)
            for item in payload.get("items") or []:
                rec_id = str(item.get("record_id") or "").strip()
                if not rec_id:
                    continue
                ev = EvidenceRecord(
                    citation_id=f"MCP:cari_katalog_wisata | {rec_id}",
                    source_kind="mcp_tool",
                    label=str(item.get("nama") or rec_id),
                    excerpt=f"{item.get('nama')} | tarif={item.get('tarif_ringkas')}",
                    metadata={
                        "tool": tool_name,
                        "record_id": rec_id,
                        "nama": str(item.get("nama") or ""),
                    },
                )
                self.register(ev, aliases=[rec_id, f"MCP:cek_detail_lokasi | {rec_id}"])
                added.append(ev)

        elif tool_name == "optimasi_paket_wisata" and payload.get("status") == "ok":
            agg = EvidenceRecord(
                citation_id="MCP:optimasi_paket_wisata",
                source_kind="mcp_tool",
                label=f"Paket Toba Rp{payload.get('total_biaya_estimasi')}",
                excerpt=(
                    f"anggaran={payload.get('anggaran_rupiah')}, "
                    f"total={payload.get('total_biaya_estimasi')}, "
                    f"sisa={payload.get('sisa_anggaran')}"
                ),
                metadata={"tool": tool_name, "kabupaten": payload.get("kabupaten")},
            )
            self.register(agg)
            added.append(agg)
            for var_name, item in (payload.get("paket") or {}).items():
                rec_id = str(item.get("record_id") or "").strip()
                if not rec_id:
                    continue
                ev = EvidenceRecord(
                    citation_id=f"MCP:optimasi_paket_wisata | {rec_id}",
                    source_kind="mcp_tool",
                    label=f"{item.get('nama')} ({var_name})",
                    excerpt=(
                        f"{var_name}={item.get('nama')} | "
                        f"biaya=Rp{item.get('biaya_dipakai')}"
                    ),
                    metadata={
                        "tool": tool_name,
                        "record_id": rec_id,
                        "variabel": var_name,
                        "nama": str(item.get("nama") or ""),
                    },
                )
                self.register(ev, aliases=[rec_id])
                added.append(ev)

        elif tool_name == "optimasi_paket_wisata" and payload.get("status") == "infeasible":
            anggaran = payload.get("anggaran_rupiah")
            biaya_minimum = payload.get("biaya_minimum_layak")
            alasan = str(payload.get("alasan") or "")
            excerpt_parts = []
            if anggaran is not None:
                excerpt_parts.append(f"anggaran=Rp{anggaran}")
            if biaya_minimum is not None:
                excerpt_parts.append(f"biaya_minimum_layak=Rp{biaya_minimum}")
            if alasan:
                excerpt_parts.append(f"alasan={alasan}")
            evidence = EvidenceRecord(
                citation_id="MCP:optimasi_paket_wisata",
                source_kind="mcp_tool",
                label=f"Paket tidak layak pada anggaran Rp{anggaran}",
                excerpt=" | ".join(excerpt_parts),
                metadata={
                    "tool": tool_name,
                    "status": "infeasible",
                    "anggaran_rupiah": anggaran,
                    "biaya_minimum_layak": biaya_minimum,
                },
            )
            self.register(evidence)
            added.append(evidence)

        elif tool_name == "hitung_rute_optimal" and payload.get("status") == "ok":
            lintasan = str(payload.get("lintasan_teks") or "").strip()
            citation_id = (
                f"MCP:hitung_rute_optimal | {lintasan}"
                if lintasan
                else "MCP:hitung_rute_optimal"
            )
            ev = EvidenceRecord(
                citation_id=citation_id,
                source_kind="mcp_tool",
                label=f"Rute {lintasan or payload.get('algoritma', '')}".strip(),
                excerpt=f"{lintasan} ({payload.get('total_jarak_km')} km)",
                metadata={"tool": tool_name, "algoritma": payload.get("algoritma")},
            )
            self.register(
                ev,
                aliases=["MCP:hitung_rute_optimal"] if lintasan else None,
            )
            added.append(ev)

        return added

    def lookup(self, raw_tag: str) -> EvidenceRecord | None:
        """Cari bukti terdaftar dari teks sitasi dalam kurung siku secara ketat."""
        inner = raw_tag.strip().lstrip("[").rstrip("]").strip()
        if not inner:
            return None

        if inner.upper().startswith("MCP:"):
            norm_mcp = _normalize_mcp_key(inner)
            canonical = self._aliases.get(norm_mcp.lower()) or self._aliases.get(
                norm_mcp.replace(" | ", "|").lower()
            )
            return self._records.get(canonical) if canonical else None

        leading_id = inner.split("|", 1)[0].strip()
        canonical = self._aliases.get(inner.lower()) or self._aliases.get(leading_id.lower())
        return self._records.get(canonical) if canonical else None

    def lookup_name_tag(self, raw_tag: str) -> EvidenceRecord | None:
        """Petakan tag nama ke satu-satunya catatan bukti yang cocok pada giliran ini."""
        parts = raw_tag.strip().split("|", 1)
        if len(parts) != 2:
            return None

        tool_name = re.sub(r"^MCP\s*:\s*", "", parts[0].strip(), flags=re.IGNORECASE)
        tool_key = _normalize_name_match(tool_name)
        name_key = _normalize_name_match(parts[1])
        if not tool_key or not name_key:
            return None

        matches = []
        for record in self._records.values():
            metadata = record.metadata or {}
            if _normalize_name_match(metadata.get("tool")) != tool_key:
                continue
            if any(
                _normalize_name_match(metadata.get(field)) == name_key
                for field in ("nama", "judul")
            ):
                matches.append(record)
        return matches[0] if len(matches) == 1 else None

    def all_records(self) -> list[EvidenceRecord]:
        """Kembalikan seluruh entri bukti yang teregistrasi pada permintaan ini."""
        return list(self._records.values())


def cari_dokumen_pengetahuan(
    kueri: str,
    kategori: str | None = None,
    tipe_sumber: Literal["dokumen", "dataset"] | None = None,
    top_k: int = 3,
    threshold: float | None = None,
    retriever: TobaKnowledgeRetriever | None = None,
) -> dict[str, Any]:
    """Cari potongan regulasi/SOP dan fakta terstruktur dengan filter per-chunk >= threshold."""
    query_clean = (kueri or "").strip()
    if len(query_clean) < 3:
        raise ValueError("Parameter kueri minimal berisi 3 karakter.")
    if top_k < 1 or top_k > 5:
        raise ValueError("Parameter top_k harus berada di antara 1 dan 5.")

    active_retriever = retriever or get_default_retriever()
    active_threshold = threshold if threshold is not None else active_retriever.threshold
    res = active_retriever.search_with_guardrail(
        query=query_clean,
        top_k=top_k,
        threshold=active_threshold,
        category=kategori,
        source_type=tipe_sumber,
        filter_per_chunk=True,
    )

    if res["status"] == "rejected" or not res["results"]:
        return {
            "status": "NO_RELEVANT_CHUNKS_ABOVE_THRESHOLD",
            "top_similarity": round(float(res.get("similarity", 0.0)), 4),
            "threshold": round(float(active_threshold), 2),
            "pesan": res.get("message", "Di luar cakupan dokumen korpus"),
            "chunks": [],
            "filtered_out_count": int(res.get("filtered_out_count", 0)),
        }

    formatted_chunks: list[dict[str, Any]] = []
    for hit in res["results"]:
        meta = hit.get("metadata") or {}
        chunk_id = str(hit.get("id") or "")
        doc_id = str(meta.get("doc_id") or meta.get("record_id") or meta.get("source_type") or "")
        judul = str(meta.get("judul") or meta.get("title") or doc_id or chunk_id)
        formatted_chunks.append(
            {
                "chunk_id": chunk_id,
                "doc_id": doc_id,
                "judul": judul,
                "tahun": meta.get("tahun"),
                "status_dokumen": meta.get("status"),
                "kategori": meta.get("kategori"),
                "source_type": meta.get("source_type"),
                "similarity": round(float(hit["similarity"]), 4),
                "teks": hit.get("document") or hit.get("dokumen") or "",
            }
        )

    return {
        "status": "ok",
        "top_similarity": round(float(res["similarity"]), 4),
        "threshold": round(float(active_threshold), 2),
        "filtered_out_count": int(res.get("filtered_out_count", 0)),
        "chunks": formatted_chunks,
        "catatan_verifikasi": (
            "Skor cosine similarity tinggi tidak otomatis membuktikan isi chunk menjawab "
            "pertanyaan secara harfiah (mis. proyeksi kunjungan vs daftar harga tiket). "
            "Periksa isi teks, tahun dokumen, dan status keberlakuannya sebelum menyimpulkan."
        ),
    }


def format_rag_context_for_prompt(rag_result: dict[str, Any]) -> str:
    """Format hasil RAG menjadi blok konteks berlabel ID yang dibungkus aman."""
    if rag_result.get("status") != "ok" or not rag_result.get("chunks"):
        return wrap_tool_observation("cari_dokumen_pengetahuan", rag_result)

    lines = [
        f"STATUS: {rag_result['status']} | CATATAN: {rag_result.get('catatan_verifikasi', '')}"
    ]
    for ch in rag_result["chunks"]:
        tahun_part = f" | tahun={ch['tahun']}" if ch.get("tahun") else ""
        status_part = f" | status={ch['status_dokumen']}" if ch.get("status_dokumen") else ""
        lines.append(
            f"[{ch['chunk_id']} | doc={ch['doc_id']} | {ch['judul']}{tahun_part}{status_part} "
            f"| sim={ch['similarity']:.4f}] {ch['teks']}"
        )
    return wrap_tool_observation("cari_dokumen_pengetahuan", "\n".join(lines))


def _iter_citation_matches(text: str) -> list[tuple[int, int, str]]:
    """Temukan seluruh span (start, end, inner_tag) sitasi terurut posisi."""
    matches: list[tuple[int, int, str]] = []
    for pattern in (_RAG_DOC_TAG_RE, _RAG_DATA_TAG_RE, _MCP_TAG_RE, _HEX_ID_TAG_RE):
        for match in pattern.finditer(text):
            matches.append((match.start(), match.end(), match.group(1)))
    matches.sort(key=lambda item: item[0])

    deduped: list[tuple[int, int, str]] = []
    last_end = -1
    for start, end, inner in matches:
        if start >= last_end:
            deduped.append((start, end, inner))
            last_end = end
    return deduped


def expand_multi_id_tags(text: str) -> str:
    """Pecah tag gabungan seperti [D06-c123, D07-c066] menjadi tag terpisah agar tiap ID diverifikasi."""

    def _split(match: re.Match[str]) -> str:
        ids = [part.strip() for part in re.split(r"[,;]", match.group(1)) if part.strip()]
        return " ".join(f"[{item}]" for item in ids)

    return _MULTI_ID_TAG_RE.sub(_split, str(text or ""))


def _normalize_wrapped_mcp_tags(text: str) -> str:
    """Gabungkan jeda baris yang terlipat di dalam satu tag MCP."""
    return re.sub(
        r"\[(MCP:[^\]]+)\]",
        lambda match: "[" + re.sub(r"\s+", " ", match.group(1)).strip() + "]",
        text,
        flags=re.IGNORECASE | re.DOTALL,
    )


def extract_citation_tags(text: str) -> list[str]:
    """Ekstrak seluruh token sitasi berformat kurung siku dalam teks."""
    return [inner for _, _, inner in _iter_citation_matches(text)]


def _strip_phantom_tags(segment: str, registry: EvidenceRegistry) -> str:
    """Hapus tag sitasi palsu dari satu kalimat/baris tanpa merusak tag yang sah."""
    matches = _iter_citation_matches(segment)
    if not matches:
        return segment
    out: list[str] = []
    cursor = 0
    for start, end, inner in matches:
        out.append(segment[cursor:start])
        if registry.lookup(inner) is not None:
            out.append(segment[start:end])
        cursor = end
    out.append(segment[cursor:])
    rebuilt = "".join(out)
    rebuilt = re.sub(r"\s{2,}", " ", rebuilt)
    rebuilt = re.sub(r"\s+([.,;:])", r"\1", rebuilt)
    return rebuilt.strip()


def _normalize_amount(amount: str, scale: str | None = None) -> int:
    normalized = re.sub(r",(?:00|-)?$", "", amount.strip())
    value = int(re.sub(r"\D", "", normalized) or "0")
    multiplier = {"ribu": 1_000, "juta": 1_000_000, "miliar": 1_000_000_000}
    return value * multiplier.get((scale or "").lower(), 1)


def _rupiah_amounts(text: str) -> set[int]:
    amounts: set[int] = set()
    for match in _RUPIAH_AMOUNT_RE.finditer(text):
        amount = match.group("rp_amount") or match.group("plain_amount")
        scale = match.group("rp_scale") or match.group("plain_scale")
        if amount:
            amounts.add(_normalize_amount(amount, scale))
    return amounts


def extract_rupiah_amounts(text: str) -> set[int]:
    """Ekstrak nominal Rupiah dari pertanyaan untuk mempertahankan angka yang diberikan pengguna."""
    return _rupiah_amounts(str(text or ""))


def _evidence_rupiah_amounts(record: EvidenceRecord) -> set[int]:
    amounts = _rupiah_amounts(record.excerpt)
    amounts.update(
        _normalize_amount(match.group(0))
        for match in _PLAIN_AMOUNT_RE.finditer(record.excerpt)
    )
    return amounts


def extract_verified_evidence_amounts(records: list[EvidenceRecord]) -> set[int]:
    """Ambil nominal yang didukung oleh bukti terverifikasi untuk kesinambungan sesi."""
    amounts: set[int] = set()
    for record in records:
        amounts.update(_evidence_rupiah_amounts(record))
    return amounts


def _meaningful_sentence_count(text: str) -> int:
    count = 0
    for line in text.splitlines():
        for sentence in _SENTENCE_SPLIT_RE.split(line):
            without_citations = re.sub(r"\[[^\]]+\]", " ", sentence)
            if re.search(r"[^\W\d_]", without_citations, flags=re.UNICODE):
                count += 1
    return count


def verify_and_clean_citations(
    answer: str,
    registry: EvidenceRegistry,
    *,
    allowed_amounts: set[int] | None = None,
    remove_unsupported_sentences: bool = True,
) -> CitationAuditResult:
    """Audit setiap sitasi pada jawaban akhir terhadap EvidenceRegistry sesi aktif."""
    raw_text = _normalize_wrapped_mcp_tags(expand_multi_id_tags((answer or "").strip()))
    raw_tags = extract_citation_tags(raw_text)
    warnings: list[str] = []
    seen_name_tags: set[str] = set()
    name_lookup = getattr(registry, "lookup_name_tag", None)
    if callable(name_lookup):
        for tag in raw_tags:
            if tag in seen_name_tags or registry.lookup(tag) is not None:
                continue
            seen_name_tags.add(tag)
            record = name_lookup(tag)
            if record is None:
                continue
            tag_pattern = re.compile(r"\[" + re.escape(tag) + r"\]")
            raw_text = tag_pattern.sub(
                lambda _match: f"[{record.citation_id}]",
                raw_text,
            )
            warnings.append(
                f"Sitasi berbasis nama [{tag}] berhasil dipetakan ke "
                f"[{record.citation_id}]."
            )

    verified_by_id: dict[str, EvidenceRecord] = {}
    phantom_tags: list[str] = []
    verified_tag_count = 0
    cleaned_answer = raw_text
    monetary_issue = False
    original_meaningful_count = _meaningful_sentence_count(raw_text)

    if raw_tags or _rupiah_amounts(raw_text):
        cleaned_lines: list[str] = []
        for line in raw_text.splitlines():
            if not line.strip():
                cleaned_lines.append("")
                continue
            sentences = _SENTENCE_SPLIT_RE.split(line)
            kept_sentences: list[str] = []
            for sent in sentences:
                sent_tags = extract_citation_tags(sent)
                sent_records = [registry.lookup(tag) for tag in sent_tags]
                valid_records = [record for record in sent_records if record is not None]
                for tag, record in zip(sent_tags, sent_records):
                    if record is None and tag not in phantom_tags:
                        phantom_tags.append(tag)

                sentence_amounts = _rupiah_amounts(sent)
                supported_amounts: set[int] = set()
                for record in valid_records:
                    supported_amounts.update(_evidence_rupiah_amounts(record))
                supported_amounts.update(allowed_amounts or set())
                unsupported_amounts = sentence_amounts - supported_amounts
                if sentence_amounts and unsupported_amounts:
                    monetary_issue = True
                    if valid_records:
                        rejected = ", ".join(
                            f"[{tag}]"
                            for tag in sent_tags
                            if registry.lookup(tag) is not None
                        )
                        warnings.append(
                            "Nominal Rupiah pada kalimat tidak didukung oleh bukti "
                            f"yang disitir: {rejected}."
                        )
                    continue

                if not sent_tags:
                    kept_sentences.append(sent)
                    continue

                has_verified = bool(valid_records)
                has_phantom = len(valid_records) != len(sent_tags)
                if has_phantom and not has_verified and remove_unsupported_sentences:
                    continue
                stripped = _strip_phantom_tags(sent, registry)
                if stripped:
                    kept_sentences.append(stripped)
                    for record in valid_records:
                        verified_by_id[record.citation_id] = record
                        verified_tag_count += 1
            rebuilt_line = " ".join(kept_sentences).strip()
            if rebuilt_line:
                cleaned_lines.append(rebuilt_line)

        cleaned_answer = "\n".join(cleaned_lines).strip()
        if phantom_tags:
            warnings.append(
                "Ditemukan sitasi yang tidak berasal dari observasi sesi ini: "
                + ", ".join(phantom_tags)
            )
        if monetary_issue:
            warnings.append(
                "Klaim nominal Rupiah tanpa bukti yang cocok telah dihapus sebagai belum terverifikasi."
            )
            remaining_meaningful_count = _meaningful_sentence_count(cleaned_answer)
            remaining_has_verified_citation = any(
                registry.lookup(tag) is not None
                for tag in extract_citation_tags(cleaned_answer)
            )
            if (
                original_meaningful_count > 0
                and remaining_meaningful_count * 2 < original_meaningful_count
                and not remaining_has_verified_citation
            ):
                cleaned_answer = (
                    "Angka pada jawaban tidak dapat diverifikasi (belum terverifikasi); "
                    "silakan ulangi pertanyaan agar data terbaru dapat diperiksa."
                )
            elif cleaned_answer:
                cleaned_answer += (
                    "\n\nCatatan: nominal Rupiah tersebut belum terverifikasi."
                )
            else:
                cleaned_answer = (
                    "Maaf, klaim nominal Rupiah tidak dapat diverifikasi dan telah dihapus "
                    "karena belum terverifikasi."
                )
        elif not cleaned_answer and phantom_tags:
            cleaned_answer = (
                "Maaf, jawaban tidak dapat diverifikasi karena rujukan sumber "
                "tidak cocok dengan bukti yang diterima pada sesi ini."
            )

    cleaned_answer = sanitize_output(cleaned_answer)
    precision = (
        verified_tag_count / len(raw_tags)
        if raw_tags
        else (0.0 if monetary_issue else 1.0)
    )

    return CitationAuditResult(
        cleaned_answer=cleaned_answer,
        raw_citations_found=raw_tags,
        verified_citations=list(verified_by_id.values()),
        phantom_citations=phantom_tags,
        has_phantom_citations=bool(phantom_tags),
        citation_precision=round(precision, 4),
        warnings=warnings,
    )
