"""Tests for L2 ChromaDB embedding (embedder.py) and semantic search (search.py)."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

import pytest

from memory.embedder import (
    COLLECTION_PREFERENCES,
    COLLECTION_SKILLS,
    COLLECTION_STAR_STORIES,
    _collection_for_path,
    extract_preference_records,
    extract_skill_records,
    extract_story_records,
    get_changed_wiki_files,
    embed_wiki_file,
    rebuild_all,
)
from memory.search import query


# ---------------------------------------------------------------------------
# Fake embedding function — deterministic, no model download
# ---------------------------------------------------------------------------


class FakeEF:
    """Deterministic embedding function for unit tests (no model download).

    Implements the ChromaDB EmbeddingFunction protocol including name(),
    embed_query() to satisfy ChromaDB 1.5+ validation.
    """

    @staticmethod
    def name() -> str:
        return "fake-ef"

    @staticmethod
    def is_legacy() -> bool:
        return False

    def _embed(self, texts: list[str]) -> list[list[float]]:
        result = []
        for s in texts:
            h = int(hashlib.md5(s.encode()).hexdigest(), 16)
            # Stable MD5-based 8-dimensional vectors
            vec = [(h >> (i * 8) & 0xFF) / 255.0 for i in range(8)]
            result.append(vec)
        return result

    def __call__(self, input: list[str]) -> list[list[float]]:
        return self._embed(input)

    def embed_query(self, input: list[str]) -> list[list[float]]:
        return self._embed(input)


@pytest.fixture()
def fake_ef() -> FakeEF:
    return FakeEF()


@pytest.fixture()
def ephemeral_client():
    import chromadb  # noqa: PLC0415

    # allow_reset=True + reset() ensures a clean slate per test
    client = chromadb.EphemeralClient(settings=chromadb.Settings(allow_reset=True))
    client.reset()
    yield client
    client.reset()


# ---------------------------------------------------------------------------
# Test fixtures: wiki files
# ---------------------------------------------------------------------------


@pytest.fixture()
def domain_wiki_file(tmp_path: Path) -> Path:
    """A domain wiki file (wiki/domains/embedded.md) with skill bullets."""
    p = tmp_path / "wiki" / "domains" / "embedded.md"
    p.parent.mkdir(parents=True)
    p.write_text(
        "# Embedded\n\n"
        "## Skills\n\n"
        "- RTOS firmware development on ARM Cortex-M4\n"
        "- Memory optimization for constrained microcontrollers\n"
        "- FreeRTOS task scheduling and interrupt handling\n\n"
        "## STAR Stories\n\nNo stories yet.\n\n"
        "## Use When\n\nUse for embedded systems and firmware roles.\n",
        encoding="utf-8",
    )
    return p


@pytest.fixture()
def story_wiki_file(tmp_path: Path) -> Path:
    """A stories wiki file (wiki/stories/perf.md) with a STAR story."""
    p = tmp_path / "wiki" / "stories" / "perf.md"
    p.parent.mkdir(parents=True)
    p.write_text(
        "# Performance Story\n\n"
        "## STAR Stories\n\n"
        "**Situation:** Legacy API returning results in 800ms average.\n"
        "**Task:** Reduce latency below 100ms.\n"
        "**Action:** Introduced caching and query optimisation.\n"
        "**Result:** Achieved 90ms p50 latency, 6x improvement.\n\n"
        "## Use When\n\n"
        "Use when role requires performance engineering or optimisation experience.\n",
        encoding="utf-8",
    )
    return p


@pytest.fixture()
def preferences_wiki_file(tmp_path: Path) -> Path:
    """A preferences wiki file (wiki/profile/preferences.md)."""
    p = tmp_path / "wiki" / "profile" / "preferences.md"
    p.parent.mkdir(parents=True)
    p.write_text(
        "# Preferences\n\n"
        "- Remote-first or hybrid roles only\n"
        "- Prefers small teams with high autonomy\n",
        encoding="utf-8",
    )
    return p


@pytest.fixture()
def tmp_hashes(tmp_path: Path) -> Path:
    hp = tmp_path / "wiki" / "meta" / ".hashes.json"
    hp.parent.mkdir(parents=True, exist_ok=True)
    hp.write_text("{}", encoding="utf-8")
    return hp


# ---------------------------------------------------------------------------
# Extraction logic (pure Python, no ChromaDB needed)
# ---------------------------------------------------------------------------


class TestExtractSkillRecords:
    def test_returns_one_record_per_bullet(self, domain_wiki_file):
        records = extract_skill_records(domain_wiki_file)
        assert len(records) == 3

    def test_record_has_required_metadata_keys(self, domain_wiki_file):
        records = extract_skill_records(domain_wiki_file)
        meta = records[0]["metadata"]
        assert meta["type"] == "skill"
        assert meta["domain"] == "embedded"
        assert "source_file" in meta

    def test_empty_skills_section_returns_empty_list(self, tmp_path):
        p = tmp_path / "wiki" / "domains" / "general.md"
        p.parent.mkdir(parents=True)
        p.write_text("# General\n\n## Skills\n\n<!-- No entries yet. -->\n", encoding="utf-8")
        assert extract_skill_records(p) == []

    def test_bullet_prefix_stripped(self, domain_wiki_file):
        records = extract_skill_records(domain_wiki_file)
        assert not records[0]["text"].startswith("- ")


class TestExtractStoryRecords:
    def test_returns_one_record_for_star_file(self, story_wiki_file):
        records = extract_story_records(story_wiki_file)
        assert len(records) == 1

    def test_embed_text_contains_situation(self, story_wiki_file):
        records = extract_story_records(story_wiki_file)
        assert "Legacy API" in records[0]["text"]

    def test_embed_text_contains_use_when(self, story_wiki_file):
        records = extract_story_records(story_wiki_file)
        assert "Use when" in records[0]["text"]

    def test_source_file_in_metadata(self, story_wiki_file):
        records = extract_story_records(story_wiki_file)
        assert "source_file" in records[0]["metadata"]

    def test_empty_star_section_returns_empty_list(self, tmp_path):
        p = tmp_path / "wiki" / "stories" / "empty.md"
        p.parent.mkdir(parents=True)
        p.write_text("# Empty\n\n## Use When\nSome context.\n", encoding="utf-8")
        assert extract_story_records(p) == []


class TestExtractPreferenceRecords:
    def test_returns_one_record_per_bullet(self, preferences_wiki_file):
        records = extract_preference_records(preferences_wiki_file)
        assert len(records) == 2

    def test_record_type_is_preference(self, preferences_wiki_file):
        records = extract_preference_records(preferences_wiki_file)
        assert records[0]["metadata"]["type"] == "preference"


class TestCollectionForPath:
    def test_domains_maps_to_skills(self, tmp_path):
        p = tmp_path / "wiki" / "domains" / "embedded.md"
        assert _collection_for_path(p) == COLLECTION_SKILLS

    def test_stories_maps_to_star_stories(self, tmp_path):
        p = tmp_path / "wiki" / "stories" / "foo.md"
        assert _collection_for_path(p) == COLLECTION_STAR_STORIES

    def test_preferences_md_maps_to_preferences(self, tmp_path):
        p = tmp_path / "wiki" / "profile" / "preferences.md"
        assert _collection_for_path(p) == COLLECTION_PREFERENCES

    def test_unrecognised_path_returns_none(self, tmp_path):
        p = tmp_path / "wiki" / "profile" / "other.md"
        assert _collection_for_path(p) is None


# ---------------------------------------------------------------------------
# Embedding + search (uses EphemeralClient + FakeEF — no model download)
# ---------------------------------------------------------------------------


class TestEmbedWikiFile:
    def test_returns_count_of_embedded_records(
        self, domain_wiki_file, tmp_hashes, tmp_path, ephemeral_client, fake_ef
    ):
        n = embed_wiki_file(
            domain_wiki_file,
            hashes_path=tmp_hashes,
            wiki_base=tmp_path,
            client=ephemeral_client,
            embedding_function=fake_ef,
        )
        assert n == 3

    def test_updates_embedded_hash(
        self, domain_wiki_file, tmp_hashes, tmp_path, ephemeral_client, fake_ef
    ):
        embed_wiki_file(
            domain_wiki_file,
            hashes_path=tmp_hashes,
            wiki_base=tmp_path,
            client=ephemeral_client,
            embedding_function=fake_ef,
        )
        hashes = json.loads(tmp_hashes.read_text())
        key = "wiki/domains/embedded.md"
        assert key in hashes
        assert "embedded" in hashes[key]

    def test_returns_zero_for_non_embeddable_file(
        self, tmp_path, tmp_hashes, ephemeral_client, fake_ef
    ):
        p = tmp_path / "wiki" / "profile" / "other.md"
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text("# Other\n\nSome text.\n", encoding="utf-8")
        n = embed_wiki_file(
            p,
            hashes_path=tmp_hashes,
            wiki_base=tmp_path,
            client=ephemeral_client,
            embedding_function=fake_ef,
        )
        assert n == 0

    def test_upsert_is_idempotent(
        self, domain_wiki_file, tmp_hashes, tmp_path, ephemeral_client, fake_ef
    ):
        embed_wiki_file(
            domain_wiki_file,
            hashes_path=tmp_hashes,
            wiki_base=tmp_path,
            client=ephemeral_client,
            embedding_function=fake_ef,
        )
        n2 = embed_wiki_file(
            domain_wiki_file,
            hashes_path=tmp_hashes,
            wiki_base=tmp_path,
            client=ephemeral_client,
            embedding_function=fake_ef,
        )
        # second embed should still report the same count (upsert, not duplicate)
        assert n2 == 3
        collection = ephemeral_client.get_collection(COLLECTION_SKILLS, embedding_function=fake_ef)
        assert collection.count() == 3


class TestGetChangedWikiFiles:
    def test_new_wiki_file_is_changed(
        self, domain_wiki_file, tmp_hashes, tmp_path
    ):
        wiki_dir = tmp_path / "wiki"
        changed = get_changed_wiki_files(wiki_dir=wiki_dir, hashes_path=tmp_hashes)
        assert domain_wiki_file in changed

    def test_embedded_file_is_not_changed(
        self, domain_wiki_file, tmp_hashes, tmp_path, ephemeral_client, fake_ef
    ):
        wiki_dir = tmp_path / "wiki"
        embed_wiki_file(
            domain_wiki_file,
            hashes_path=tmp_hashes,
            wiki_base=tmp_path,
            client=ephemeral_client,
            embedding_function=fake_ef,
        )
        changed = get_changed_wiki_files(wiki_dir=wiki_dir, hashes_path=tmp_hashes)
        assert domain_wiki_file not in changed

    def test_modified_file_appears_as_changed(
        self, domain_wiki_file, tmp_hashes, tmp_path, ephemeral_client, fake_ef
    ):
        wiki_dir = tmp_path / "wiki"
        embed_wiki_file(
            domain_wiki_file,
            hashes_path=tmp_hashes,
            wiki_base=tmp_path,
            client=ephemeral_client,
            embedding_function=fake_ef,
        )
        # Modify the file
        domain_wiki_file.write_text(
            domain_wiki_file.read_text(encoding="utf-8") + "\n- New skill added\n",
            encoding="utf-8",
        )
        changed = get_changed_wiki_files(wiki_dir=wiki_dir, hashes_path=tmp_hashes)
        assert domain_wiki_file in changed

    def test_empty_wiki_dir_returns_empty_list(self, tmp_path):
        missing = tmp_path / "no_wiki"
        assert get_changed_wiki_files(wiki_dir=missing) == []


class TestRebuildAll:
    def test_returns_total_record_count(
        self, domain_wiki_file, story_wiki_file, tmp_hashes, tmp_path, ephemeral_client, fake_ef
    ):
        wiki_dir = tmp_path / "wiki"
        total = rebuild_all(
            wiki_dir=wiki_dir,
            hashes_path=tmp_hashes,
            client=ephemeral_client,
            embedding_function=fake_ef,
        )
        # 3 skill records + 1 story record = 4
        assert total == 4

    def test_clears_existing_collections_before_rebuild(
        self, domain_wiki_file, tmp_hashes, tmp_path, ephemeral_client, fake_ef
    ):
        wiki_dir = tmp_path / "wiki"
        rebuild_all(
            wiki_dir=wiki_dir,
            hashes_path=tmp_hashes,
            client=ephemeral_client,
            embedding_function=fake_ef,
        )
        # Remove one skill from the file
        domain_wiki_file.write_text(
            "# Embedded\n\n## Skills\n\n- Only one skill now\n",
            encoding="utf-8",
        )
        rebuild_all(
            wiki_dir=wiki_dir,
            hashes_path=tmp_hashes,
            client=ephemeral_client,
            embedding_function=fake_ef,
        )
        collection = ephemeral_client.get_collection(COLLECTION_SKILLS, embedding_function=fake_ef)
        assert collection.count() == 1


# ---------------------------------------------------------------------------
# query() — semantic search
# ---------------------------------------------------------------------------


class TestQuery:
    def test_empty_collection_returns_empty_list(self, ephemeral_client, fake_ef):
        results = query(
            "anything",
            type="skill",
            client=ephemeral_client,
            embedding_function=fake_ef,
        )
        assert results == []

    def test_nonexistent_collection_returns_empty_list(self, ephemeral_client, fake_ef):
        # Collection was never created
        results = query(
            "anything",
            type="preference",
            client=ephemeral_client,
            embedding_function=fake_ef,
        )
        assert results == []

    def test_returns_results_after_embedding(
        self, domain_wiki_file, tmp_hashes, tmp_path, ephemeral_client, fake_ef
    ):
        embed_wiki_file(
            domain_wiki_file,
            hashes_path=tmp_hashes,
            wiki_base=tmp_path,
            client=ephemeral_client,
            embedding_function=fake_ef,
        )
        results = query(
            "memory optimization embedded systems",
            type="skill",
            client=ephemeral_client,
            embedding_function=fake_ef,
        )
        assert len(results) > 0

    def test_result_has_expected_keys(
        self, domain_wiki_file, tmp_hashes, tmp_path, ephemeral_client, fake_ef
    ):
        embed_wiki_file(
            domain_wiki_file,
            hashes_path=tmp_hashes,
            wiki_base=tmp_path,
            client=ephemeral_client,
            embedding_function=fake_ef,
        )
        results = query(
            "RTOS firmware",
            type="skill",
            client=ephemeral_client,
            embedding_function=fake_ef,
        )
        assert all("text" in r and "metadata" in r and "distance" in r for r in results)

    def test_star_story_query_returns_source_file_in_metadata(
        self, story_wiki_file, tmp_hashes, tmp_path, ephemeral_client, fake_ef
    ):
        embed_wiki_file(
            story_wiki_file,
            hashes_path=tmp_hashes,
            wiki_base=tmp_path,
            client=ephemeral_client,
            embedding_function=fake_ef,
        )
        results = query(
            "tell me about improving performance",
            type="star_story",
            client=ephemeral_client,
            embedding_function=fake_ef,
        )
        assert len(results) > 0
        assert "source_file" in results[0]["metadata"]

    def test_domain_filter_limits_results(
        self, domain_wiki_file, tmp_hashes, tmp_path, ephemeral_client, fake_ef
    ):
        embed_wiki_file(
            domain_wiki_file,
            hashes_path=tmp_hashes,
            wiki_base=tmp_path,
            client=ephemeral_client,
            embedding_function=fake_ef,
        )
        results_embedded = query(
            "firmware",
            type="skill",
            domain="embedded",
            client=ephemeral_client,
            embedding_function=fake_ef,
        )
        results_wrong = query(
            "firmware",
            type="skill",
            domain="nonexistent_domain",
            client=ephemeral_client,
            embedding_function=fake_ef,
        )
        assert len(results_embedded) > 0
        assert results_wrong == []

    def test_top_k_caps_results(
        self, domain_wiki_file, tmp_hashes, tmp_path, ephemeral_client, fake_ef
    ):
        embed_wiki_file(
            domain_wiki_file,
            hashes_path=tmp_hashes,
            wiki_base=tmp_path,
            client=ephemeral_client,
            embedding_function=fake_ef,
        )
        results = query(
            "RTOS",
            type="skill",
            top_k=1,
            client=ephemeral_client,
            embedding_function=fake_ef,
        )
        assert len(results) == 1

    def test_unknown_type_raises_value_error(self, ephemeral_client, fake_ef):
        with pytest.raises(ValueError, match="Unknown type"):
            query("test", type="invalid_type", client=ephemeral_client, embedding_function=fake_ef)

    def test_integration_embed_changed_then_queryable(
        self, domain_wiki_file, tmp_hashes, tmp_path, ephemeral_client, fake_ef
    ):
        """After embed --changed logic picks up a new file, it becomes queryable."""
        wiki_dir = tmp_path / "wiki"

        # File is initially in changed list
        changed_before = get_changed_wiki_files(wiki_dir=wiki_dir, hashes_path=tmp_hashes)
        assert domain_wiki_file in changed_before

        # Embed the changed file
        embed_wiki_file(
            domain_wiki_file,
            hashes_path=tmp_hashes,
            wiki_base=tmp_path,
            client=ephemeral_client,
            embedding_function=fake_ef,
        )

        # No longer in changed list
        changed_after = get_changed_wiki_files(wiki_dir=wiki_dir, hashes_path=tmp_hashes)
        assert domain_wiki_file not in changed_after

        # And it's now queryable
        results = query(
            "RTOS firmware ARM",
            type="skill",
            client=ephemeral_client,
            embedding_function=fake_ef,
        )
        assert len(results) > 0
