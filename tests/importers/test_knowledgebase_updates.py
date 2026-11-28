"""Tests for manual knowledgebase snapshot update commands."""

from __future__ import annotations

import gzip
import io
import tarfile
import zipfile
from pathlib import Path

import mongomock
from atlas_test_support.persistence import mongo_runtime
from coyote_atlas.importers.brca_exchange import documents as brca_documents
from coyote_atlas.importers.civic import gene_documents, variant_documents
from coyote_atlas.importers.cosmic import (
    PRODUCTS,
    actionability_documents,
    mutation_census_documents,
    signature_documents,
    tsv_documents,
    vcf_documents,
)
from coyote_atlas.importers.publication import (
    clean_text,
    parse_float,
    parse_int,
)
from coyote_atlas.importers.tp53 import documents as tp53_documents


def _write(path: Path, value: str) -> Path:
    path.write_text(value, encoding="utf-8")
    return path


def _tar_gzip_member(path: Path, member_name: str, value: str) -> Path:
    compressed = gzip.compress(value.encode("utf-8"))
    with tarfile.open(path, "w") as archive:
        info = tarfile.TarInfo(member_name)
        info.size = len(compressed)
        archive.addfile(info, io.BytesIO(compressed))
    return path


def _zip_member(path: Path, member_name: str, value: str) -> Path:
    with zipfile.ZipFile(path, "w") as archive:
        archive.writestr(member_name, value)
    return path


def test_source_number_parsers_preserve_missing_values() -> None:
    assert clean_text("-") is None
    assert parse_int("") is None
    assert parse_float("NA") is None
    assert parse_int("0") == 0
    assert parse_float("0") == 0.0


def test_cosmic_import_retains_explicit_large_optional_products() -> None:
    assert {"coding_variants", "noncoding_variants", "methylation"} <= PRODUCTS.keys()


def test_brca_parser_maps_both_assemblies(tmp_path: Path) -> None:
    path = _write(
        tmp_path / "brca.tsv",
        "\t".join(
            (
                "id",
                "Chr",
                "Pos",
                "Ref",
                "Alt",
                "Genomic_Coordinate_hg38",
                "Gene_Symbol",
                "Clinical_significance_ENIGMA",
                "Clinical_significance_citations_ENIGMA",
                "Comment_on_clinical_significance_ENIGMA",
            )
        )
        + "\n1\t17\t41276045\tA\tG\t17-43124027-A-G\tBRCA1\tPathogenic\tPMID:1\treviewed\n",
    )

    document = next(brca_documents(path))

    assert document["pos"] == 41276045
    assert document["pos38"] == 43124027
    assert document["gene"] == "BRCA1"


def test_civic_parsers_support_current_feature_model(tmp_path: Path) -> None:
    feature_path = _write(
        tmp_path / "features.tsv",
        "feature_id\tfeature_civic_url\tfeature_type\tname\tfeature_aliases\tdescription\tlast_review_date\tentrez_id\n"
        "1\thttps://civicdb.org/links/features/1\tGene\tTP53\tp53\tTumor suppressor\t2026-01-01 00:00:00 UTC\t7157\n",
    )
    variant_path = _write(
        tmp_path / "variants.tsv",
        "variant_id\tvariant_civic_url\tfeature_type\tfeature_id\tfeature_name\tvariant\tvariant_types\tlast_review_date\tgene\tentrez_id\tchromosome\tstart\tstop\treference_bases\tvariant_bases\thgvs_descriptions\n"
        "2\thttps://civicdb.org/links/variants/2\tGene\t1\tTP53\tR175H\tmissense_variant\t2026-01-01 00:00:00 UTC\tTP53\t7157\t17\t7675088\t7675088\tC\tT\tNM_000546.6:c.524G>A\n",
    )

    gene = next(gene_documents(feature_path))
    variant = next(variant_documents(variant_path))

    assert gene["entrez_id"] == 7157
    assert variant["start"] == 7675088
    assert variant["hgvs_expressions"] == ["NM_000546.6:c.524G>A"]


def test_tp53_parser_does_not_invent_missing_counts(tmp_path: Path) -> None:
    path = _write(
        tmp_path / "MutationView_r21.csv",
        "MUT_ID\tc_description\tProtDescription\tSomatic_count\tGermline_count\n"
        "1\tc.524G>A\tp.Arg175His\t12\t\n",
    )

    document = next(tp53_documents(path))

    assert document["n_somatic"] == 12
    assert "n_germline" not in document


def test_cosmic_vcf_and_tsv_stream_from_tar_without_extraction(tmp_path: Path) -> None:
    vcf_path = _tar_gzip_member(
        tmp_path / "coding.tar",
        "coding.vcf.gz",
        "##fileformat=VCFv4.1\n"
        "#CHROM\tPOS\tID\tREF\tALT\tQUAL\tFILTER\tINFO\n"
        "17\t7675088\tCOSV1\tC\tT\t.\t.\tGENE=TP53;HGVSP=p.Arg175His;GENOME_SCREEN_SAMPLE_COUNT=8\n",
    )
    tsv_path = _tar_gzip_member(
        tmp_path / "classification.tar",
        "classification.tsv.gz",
        "COSMIC_PHENOTYPE_ID\tPRIMARY_SITE\nCOSO1\tlung\n",
    )

    variant = next(vcf_documents(vcf_path))
    classification = next(tsv_documents(tsv_path, ".tsv.gz"))

    assert variant["cnt"] == {"samples": 8}
    assert variant["gene"] == "TP53"
    assert variant["filter"] == "."
    assert variant["qual"] == "."
    assert variant["info"]["hgvsp"] == "p.Arg175His"
    assert variant["info"]["genome_screen_sample_count"] == "8"
    assert classification["cosmic_phenotype_id"] == "COSO1"


def test_cosmic_mutation_census_preserves_source_and_indexes_both_assemblies(
    tmp_path: Path,
) -> None:
    path = _tar_gzip_member(
        tmp_path / "cmc.tar",
        "cmc.tsv.gz",
        "GENE_NAME\tGENOMIC_MUTATION_ID\tMutation genome position GRCh37\t"
        "Mutation genome position GRCh38\tGENOMIC_WT_ALLELE_SEQ\t"
        "GENOMIC_MUT_ALLELE_SEQ\tCOSMIC_SAMPLE_MUTATED\n"
        "TP53\tCOSV1\t17:7579472-7579472\t17:7676154-7676154\tG\tA\t0\n",
    )

    document = next(mutation_census_documents(path))

    assert document["mutation_genome_position_grch37"] == "17:7579472-7579472"
    assert document["chr_grch38"] == "17"
    assert document["start_grch38"] == 7_676_154
    assert document["ref"] == "G"
    assert document["alt"] == "A"
    assert document["cosmic_sample_mutated"] == 0


def test_cosmic_actionability_derives_gene_lookup_keys(tmp_path: Path) -> None:
    path = _tar_gzip_member(
        tmp_path / "actionability.tar",
        "actionability.tsv.gz",
        "MUTATION_REMARK\tMUTATION_SELECTIVITY\n"
        "(EGFR_Exon19del or EGFR_L858R) and TP53_not_Exon4\tSet\n",
    )

    document = next(actionability_documents(path, ".tsv.gz"))

    assert document["genes"] == ["EGFR", "TP53"]


def test_cosmic_signature_matrix_is_transposed_without_losing_weights(tmp_path: Path) -> None:
    path = _zip_member(
        tmp_path / "signatures.zip",
        "COSMIC_v3.6_SBS_GRCh37.txt",
        "Type\tSBS1\tSBS2\nA[C>A]A\t0.25\t0.75\nA[C>A]C\t0.4\t0.6\n",
    )

    documents = list(signature_documents(path, signature_class="SBS", assembly="GRCh37"))

    assert [document["signature"] for document in documents] == ["SBS1", "SBS2"]
    assert documents[0]["profile"] == {"A[C>A]A": 0.25, "A[C>A]C": 0.4}


def test_brca_loader_indexes_match_runtime_contract(monkeypatch):
    """A published reference release must pass application index planning unchanged."""
    from types import SimpleNamespace

    from coyote_atlas.importers import brca_exchange as update_brca_exchange
    from coyote_mongo.index_management import build_index_plan
    from coyote_mongo.knowledgebase.brcaexchange import BRCARepository

    collection = mongomock.MongoClient().knowledgebase.brcaexchange
    monkeypatch.setattr(
        update_brca_exchange,
        "parse_args",
        lambda argv=None: SimpleNamespace(input=Path("synthetic.tsv")),
    )
    monkeypatch.setattr(update_brca_exchange, "mapped_collection", lambda *_: "brcaexchange")
    monkeypatch.setattr(update_brca_exchange, "finish_command", lambda _, run: run())

    def publish_indexes(*args, specs, **kwargs):
        for keys, options in specs[0].indexes:
            collection.create_index(list(keys), **options)
        return 0

    monkeypatch.setattr(update_brca_exchange, "execute_update", publish_indexes)
    assert update_brca_exchange.main() == 0
    repository = BRCARepository(
        SimpleNamespace(app=mongo_runtime(), brcaexchange_collection=collection)
    )
    plan = build_index_plan(
        SimpleNamespace(iter_repositories=lambda: iter([("brcaexchange", repository)])),
        include_security=False,
    )
    assert all(item["state"] == "present" for item in plan if item["collection"] == "brcaexchange")
    assert collection.index_information()["chr38_pos38_ref38_alt38"]["sparse"] is True
