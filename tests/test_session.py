"""Headless tests for the session engine (run from the repository root)."""

import json
import random
import tempfile
import unittest
from pathlib import Path

from src.config.loader import SCORE_DELTAS, load_config
from src.errors import SettingsError
from src.session import (
    CONTENT_MODES, EXERCISE_ORDER, Presentation, Session, matches_answer,
    normalize_settings, parse_score_filter, parse_time,
)


DECK = {
    "first": {
        "enabled": True,
        "one": {
            "front": {"text": "Hello", "audio": "hello.mp3"},
            "back": {"text": "Hola"},
            "score": 10,
            "normal": 5,
            "reverse": 5,
        },
        "two": {
            "front": {"text": "Bye"},
            "back": {"text": "Adiós"},
            "score": 50,
            "normal": 1,
            "reverse": 2,
        },
    },
    "second": {
        "enabled": False,
        "three": {
            "front": {"text": "Cat"},
            "back": {"text": "Kočka"},
            "score": 20,
        },
    },
}


def write_deck(directory):
    path = Path(directory) / "deck.json"
    path.write_text(json.dumps(DECK), encoding="utf-8")
    return path


def write_simple_deck(directory, count):
    """A deck with `count` text-only cards in one enabled category."""
    cards = {
        str(index): {"front": {"text": f"f{index}"}, "back": {"text": f"b{index}"}}
        for index in range(1, count + 1)
    }
    path = Path(directory) / "deck.json"
    path.write_text(json.dumps({"c": {"enabled": True, **cards}}), encoding="utf-8")
    return path


def write_media_deck(directory, count):
    """A deck with `count` cards that have both text and a real audio file."""
    root = Path(directory)
    audio = root / "card.mp3"
    audio.write_bytes(b"fake")
    cards = {
        str(index): {
            "front": {"text": f"f{index}", "audio": audio.name},
            "back": {"text": f"b{index}", "audio": audio.name},
            "score": 50,
        }
        for index in range(1, count + 1)
    }
    path = root / "deck.json"
    path.write_text(json.dumps({"c": {"enabled": True, **cards}}), encoding="utf-8")
    return path


def connect_settings(connections, batch="1", session=""):
    data = settings()
    data["exercises"]["anki"]["enabled"] = False
    data["global"].update({"batch": batch, "session": session})
    data["exercises"]["connect"] = {
        "enabled": True,
        "settings": {
            "prompt_type": ["text_only"],
            "answer_prompt": ["text_only"],
            "answer_connections": str(connections),
        },
    }
    return data


def settings(**overrides):
    base = {
        "global": {"delay": "0", "session": "", "batch": "1", "jitter": "0"},
        "exercises": {
            "anki": {
                "enabled": True,
                "settings": {
                    "prompt_type": ["text_only"],
                    "answer_prompt": ["text_only"],
                    "other_direction": "normal",
                    "other_score": "0-100",
                    "random_score": "0",
                },
            },
        },
    }
    base.update(overrides)
    return base


class SettingsTests(unittest.TestCase):
    def test_time_strings(self):
        self.assertEqual(parse_time("1h5m30s", "x", empty=0), 3930)
        self.assertEqual(parse_time("61m30s", "x", empty=0), 3690)
        self.assertEqual(parse_time("90s", "x", empty=0), 90)
        self.assertEqual(parse_time("90", "x", empty=0), 90)
        self.assertIsNone(parse_time("", "x", empty=None))
        for raw in ("90 S", "90M", "1m1h", "abc"):
            with self.assertRaises(SettingsError):
                parse_time(raw, "x", empty=0)

    def test_score_filter(self):
        self.assertEqual(parse_score_filter("55", "x"), (55, 55))
        self.assertEqual(parse_score_filter("0-99", "x"), (0, 99))
        for raw in ("", "55-*", "44-12", "abc", "200", "0-49,80-99"):
            with self.assertRaises(SettingsError):
                parse_score_filter(raw, "x")

    def test_random_score_default_and_bounds(self):
        data = settings()
        del data["exercises"]["anki"]["settings"]["random_score"]
        parsed = normalize_settings(data)
        self.assertEqual(parsed.exercises["anki"].random_score, 10)

        data["exercises"]["anki"]["settings"]["random_score"] = "250"
        with self.assertRaises(SettingsError):
            normalize_settings(data)

    def test_answer_match_modes(self):
        expected = "Šest ěřů"
        self.assertTrue(matches_answer(expected, expected, "exact"))
        self.assertFalse(matches_answer(expected, "šest ěřů", "exact"))
        self.assertFalse(matches_answer(" Hola ", "Hola", "exact"))

        self.assertTrue(matches_answer(" Hola ", "hola", "relaxed"))
        self.assertTrue(matches_answer("Šest", "šest", "relaxed"))
        self.assertFalse(matches_answer("šest", "sest", "relaxed"))

        self.assertTrue(matches_answer("Šest ěřů", "sest eru", "ignore_diacritics"))
        self.assertTrue(matches_answer(" Šest ", "SEST", "ignore_diacritics"))
        self.assertFalse(matches_answer("šest", "sedm", "ignore_diacritics"))

    def test_answer_match_setting_validation(self):
        data = settings()
        self.assertEqual(
            normalize_settings(data).exercises["write"].answer_match, "exact")
        data["exercises"]["write"] = {"settings": {"answer_match": "relaxed"}}
        self.assertEqual(
            normalize_settings(data).exercises["write"].answer_match, "relaxed")
        data["exercises"]["write"]["settings"]["answer_match"] = "loose"
        with self.assertRaises(SettingsError):
            normalize_settings(data)

    def test_connect_scoring_defaults_to_per_pair(self):
        parsed = normalize_settings(settings())
        self.assertEqual(parsed.exercises["connect"].connect_scoring, "per_pair")

    def test_repeat_blocks_max_attempts(self):
        data = settings()
        data["exercises"]["anki"]["settings"].update(
            {"other_repeat": True, "other_attempts": "3"}
        )
        with self.assertRaises(SettingsError):
            Session(load_config(write_deck(tempfile.mkdtemp())), data, save_categories=False)

    def test_choice_counts_are_bounded(self):
        for exercise, key, field in (
            ("choose", "answer_choices", "answer_choices"),
            ("connect", "answer_connections", "answer_connections"),
        ):
            data = settings()
            data["exercises"][exercise] = {"settings": {key: "10"}}
            parsed = normalize_settings(data).exercises[exercise]
            self.assertEqual(getattr(parsed, field), 10)
            for value in ("1", "11"):
                data["exercises"][exercise]["settings"][key] = value
                with self.assertRaises(SettingsError):
                    normalize_settings(data)


class LoaderTests(unittest.TestCase):
    def test_disabled_cards_stay_in_memory(self):
        config = load_config(write_deck(tempfile.mkdtemp()))
        self.assertEqual(len(config.cards), 3)
        self.assertEqual(len(config.active_cards()), 2)
        self.assertIn("three", config.cards)
        self.assertNotIn("three", config.active_cards())


class SessionTests(unittest.TestCase):
    def test_delay_comes_before_each_batch(self):
        data = settings()
        data["global"].update({"session": "2", "batch": "1"})
        session = Session(
            load_config(write_deck(tempfile.mkdtemp())), data,
            rng=random.Random(1), save_categories=False,
        )
        events = list(session)
        self.assertEqual(
            [type(event).__name__ for event in events],
            ["Delay", "Presentation", "Delay", "Presentation"],
        )

    def test_connect_group_respects_connection_limit(self):
        session = Session(
            load_config(write_simple_deck(tempfile.mkdtemp(), 3)),
            connect_settings(2), rng=random.Random(1), save_categories=False,
        )
        sizes = [len(event.card_ids) for event in session
                 if hasattr(event, "card_ids")]
        self.assertEqual(sizes, [2])

    def test_connect_gets_delay_per_round(self):
        session = Session(
            load_config(write_simple_deck(tempfile.mkdtemp(), 6)),
            connect_settings(3, batch="2"), rng=random.Random(1),
            save_categories=False,
        )
        shapes = [
            type(event).__name__ + (f":{len(event.card_ids)}"
                                    if hasattr(event, "card_ids") else "")
            for event in session
        ]
        self.assertEqual(shapes, ["Delay", "Presentation:3",
                                  "Delay", "Presentation:3"])
        self.assertEqual(session.warnings, [])

    def test_connect_leftover_does_not_warn(self):
        session = Session(
            load_config(write_simple_deck(tempfile.mkdtemp(), 5)),
            connect_settings(3, batch="2", session="2"),
            rng=random.Random(1), save_categories=False,
        )
        list(session)
        self.assertEqual(session.warnings, [])

    def test_connect_quota_does_not_warn_about_availability(self):
        session = Session(
            load_config(write_simple_deck(tempfile.mkdtemp(), 6)),
            connect_settings(5, batch="2", session="1"),
            rng=random.Random(1), save_categories=False,
        )
        groups = [event.card_ids for event in session
                  if hasattr(event, "card_ids")]
        self.assertEqual([len(group) for group in groups], [2])
        self.assertEqual(session.warnings, [])

    def test_commit_visible_applies_each_new_presentation(self):
        config = load_config(write_simple_deck(tempfile.mkdtemp(), 3))
        session = Session(
            config, settings(), rng=random.Random(1), save_categories=False,
            count_all_directions=True,
        )
        presentations = [event for event in session
                         if hasattr(event, "card_ids")]
        self.assertEqual(len(presentations), 3)
        for presentation in presentations:
            session.commit_visible([presentation])
        session.commit_visible(presentations[:1])
        self.assertEqual(
            [config.card(key).normal for key in config.active_cards()], [1, 1, 1])

    def test_commit_visible_without_shows_restores_baseline(self):
        config = load_config(write_simple_deck(tempfile.mkdtemp(), 3))
        session = Session(
            config, settings(), rng=random.Random(1), save_categories=False,
            count_all_directions=True,
        )
        list(session)
        session.commit_visible([])
        self.assertEqual(
            [config.card(key).normal for key in config.active_cards()], [0, 0, 0])

    def test_no_break_space_is_an_ordinary_space(self):
        directory = tempfile.mkdtemp()
        path = Path(directory) / "deck.json"
        path.write_text(json.dumps({
            "c": {"enabled": True,
                  "one": {"front": {"text": "\u00a0"}, "back": {"text": "b"}}},
        }), encoding="utf-8")
        session = Session(
            load_config(path), settings(), rng=random.Random(1),
            save_categories=False,
        )
        presentation = next(event for event in session if hasattr(event, "spec"))
        self.assertEqual(presentation.spec.front.text, " ")

    def test_result_updates_and_saves_deck(self):
        path = write_deck(tempfile.mkdtemp())
        config = load_config(path)
        session = Session(config, settings(), rng=random.Random(1), save_categories=False)
        presentation = next(
            event for event in session if hasattr(event, "spec")
        )
        session.record(presentation, "easy")
        self.assertEqual(config.card("one").score, 20)
        self.assertEqual(config.card("one").count("easy"), 1)
        self.assertIsNotNone(config.card("one").last_reviewed)
        self.assertEqual(json.loads(path.read_text())["first"]["one"]["score"], 20)

    def test_custom_score_deltas(self):
        path = write_deck(tempfile.mkdtemp())
        config = load_config(path)
        session = Session(
            config, settings(), rng=random.Random(1), save_categories=False,
            score_deltas={"easy": 7, "impossible": -9},
        )
        presentation = next(event for event in session if hasattr(event, "spec"))
        session.record(presentation, "easy")
        self.assertEqual(config.card("one").score, 17)
        self.assertEqual(json.loads(path.read_text())["first"]["one"]["score"], 17)

    def test_direction_counter_only_in_random(self):
        data = settings()
        data["exercises"]["anki"]["settings"]["other_direction"] = "random"
        config = load_config(write_deck(tempfile.mkdtemp()))
        session = Session(config, data, rng=random.Random(1), save_categories=False)
        before = {key: (card.normal, card.reverse)
                  for key, card in config.cards.items()}
        presentation = next(
            event for event in session if hasattr(event, "spec")
        )
        card_id = presentation.card_ids[0]
        after = {key: (card.normal, card.reverse)
                 for key, card in config.cards.items()}
        changed = [key for key in before if before[key] != after[key]]
        self.assertEqual(changed, [card_id])
        self.assertEqual(sum(after[card_id]) - sum(before[card_id]), 1)

        forced = settings()
        config = load_config(write_deck(tempfile.mkdtemp()))
        session = Session(config, forced, rng=random.Random(1), save_categories=False)
        list(session)
        self.assertEqual(config.card("one").normal, 5)
        self.assertEqual(config.card("one").reverse, 5)

    def test_forced_direction_counter_preference(self):
        for mode, field in (("normal", "normal"), ("reverse", "reverse")):
            with self.subTest(mode=mode):
                data = settings()
                data["exercises"]["anki"]["settings"]["other_direction"] = mode
                config = load_config(write_deck(tempfile.mkdtemp()))
                session = Session(
                    config, data, rng=random.Random(1), save_categories=False,
                    count_all_directions=True,
                )
                self.assertEqual(
                    next(event for event in session if hasattr(event, "spec")).card_ids[0],
                    "one",
                )
                self.assertEqual(getattr(config.card("one"), field), 6)

    def test_score_filter_skips_cards(self):
        data = settings()
        data["exercises"]["anki"]["settings"]["other_score"] = "50-100"
        config = load_config(write_deck(tempfile.mkdtemp()))
        session = Session(config, data, rng=random.Random(1), save_categories=False)
        cards = [event.card_ids[0] for event in session if hasattr(event, "spec")]
        self.assertEqual(cards, ["two"])

    def test_anki_orders_by_lowest_score(self):
        deck = {
            "example": {
                "enabled": True,
                "high": {
                    "front": {"text": "High"},
                    "back": {"text": "High back"},
                    "score": 90,
                },
                "low": {
                    "front": {"text": "Low"},
                    "back": {"text": "Low back"},
                    "score": 5,
                },
                "mid": {
                    "front": {"text": "Mid"},
                    "back": {"text": "Mid back"},
                    "score": 40,
                },
            },
        }
        path = Path(tempfile.mkdtemp()) / "deck.json"
        path.write_text(json.dumps(deck), encoding="utf-8")
        session = Session(
            load_config(path), settings(), rng=random.Random(1), save_categories=False,
        )
        cards = [event.card_ids[0] for event in session if hasattr(event, "spec")]
        self.assertEqual(cards, ["low", "mid", "high"])

    def test_random_score_jitters_ordering(self):
        deck = {
            "example": {
                "enabled": True,
                "a": {"front": {"text": "A"}, "back": {"text": "a"}, "score": 10},
                "b": {"front": {"text": "B"}, "back": {"text": "b"}, "score": 15},
                "c": {"front": {"text": "C"}, "back": {"text": "c"}, "score": 20},
            },
        }
        path = Path(tempfile.mkdtemp()) / "deck.json"
        path.write_text(json.dumps(deck), encoding="utf-8")
        for jitter, expected in (("0", ["a", "b", "c"]),
                                 ("10", ["a", "c", "b"])):
            with self.subTest(random_score=jitter):
                data = settings()
                data["exercises"]["anki"]["settings"]["random_score"] = jitter
                session = Session(
                    load_config(path), data,
                    rng=random.Random(4), save_categories=False,
                )
                order = [
                    event.spec.card_id for event in session
                    if isinstance(event, Presentation)
                ]
                self.assertEqual(order, expected)

    def test_all_exercises_order_by_lowest_score(self):
        deck = {
            "example": {
                "enabled": True,
                "high": {
                    "front": {"text": "High"},
                    "back": {"text": "High back"},
                    "score": 90,
                },
                "low": {
                    "front": {"text": "Low"},
                    "back": {"text": "Low back"},
                    "score": 5,
                },
                "mid": {
                    "front": {"text": "Mid"},
                    "back": {"text": "Mid back"},
                    "score": 40,
                },
            },
        }
        path = Path(tempfile.mkdtemp()) / "deck.json"
        path.write_text(json.dumps(deck), encoding="utf-8")
        base = settings()["exercises"]["anki"]["settings"]
        for name in ("anki", "choose", "connect", "write"):
            with self.subTest(exercise=name):
                data = {
                    "global": {
                        "delay": "0", "session": "3", "batch": "1", "jitter": "0",
                    },
                    "exercises": {
                        name: {"enabled": True, "settings": dict(base)},
                    },
                }
                session = Session(
                    load_config(path), data,
                    rng=random.Random(1), save_categories=False,
                )
                cards = []
                for event in session:
                    if hasattr(event, "spec"):
                        cards.extend(event.card_ids)
                self.assertEqual(cards, ["low", "mid", "high"])

    def test_category_states_override_deck(self):
        path = write_deck(tempfile.mkdtemp())
        data = settings()
        data["categories"] = {"first": False, "second": True}
        config = load_config(path)
        session = Session(config, data, rng=random.Random(1), save_categories=True)
        written = json.loads(path.read_text())
        self.assertFalse(written["first"]["enabled"])
        self.assertTrue(written["second"]["enabled"])
        self.assertEqual(session.settings.global_.batch_size, 1)

    def test_single_mode_renders_only_requested_content(self):
        directory = Path(tempfile.mkdtemp())
        audio = directory / "hello.wav"
        image = directory / "hello.png"
        audio.write_bytes(b"audio")
        image.write_bytes(b"image")
        deck = {
            "example": {
                "enabled": True,
                "one": {
                    "front": {
                        "text": "Hello", "audio": audio.name, "image": image.name,
                    },
                    "back": {"text": "Hola", "audio": audio.name},
                    "score": 50,
                },
            },
        }
        path = directory / "deck.json"
        path.write_text(json.dumps(deck), encoding="utf-8")
        data = settings()
        data["exercises"]["anki"]["settings"]["prompt_type"] = ["audio_only"]
        data["exercises"]["anki"]["settings"]["answer_prompt"] = ["text_only"]
        session = Session(
            load_config(path), data, rng=random.Random(1), save_categories=False,
        )
        event = next(item for item in session if isinstance(item, Presentation))
        self.assertIsNone(event.spec.front.text)
        self.assertIsNone(event.spec.front.image)
        self.assertTrue(event.spec.front.audio.endswith("hello.wav"))
        self.assertEqual(event.spec.back.text, "Hola")
        self.assertIsNone(event.spec.back.audio)

    def test_combined_modes_render_only_requested_parts(self):
        directory = Path(tempfile.mkdtemp())
        audio = directory / "hello.wav"
        image = directory / "hello.png"
        audio.write_bytes(b"audio")
        image.write_bytes(b"image")
        deck = {
            "example": {
                "enabled": True,
                "one": {
                    "front": {
                        "text": "Hello", "sub": "hi",
                        "audio": audio.name, "image": image.name,
                    },
                    "back": {
                        "text": "Hola", "sub": "hola",
                        "audio": audio.name, "image": image.name,
                    },
                    "score": 50,
                },
            },
        }
        path = directory / "deck.json"
        path.write_text(json.dumps(deck), encoding="utf-8")
        expected = {
            "text_audio": (True, True, False),
            "text_image": (True, False, True),
            "audio_image": (False, True, True),
        }
        for mode, (text, audio_part, image_part) in expected.items():
            with self.subTest(mode=mode):
                data = settings()
                data["exercises"]["anki"]["settings"]["prompt_type"] = [mode]
                data["exercises"]["anki"]["settings"]["answer_prompt"] = [mode]
                session = Session(
                    load_config(path), data,
                    rng=random.Random(1), save_categories=False,
                )
                event = next(item for item in session if isinstance(item, Presentation))
                for face in (event.spec.front, event.spec.back):
                    self.assertEqual(bool(face.text), text)
                    self.assertEqual(bool(face.sub), text)
                    self.assertEqual(bool(face.audio), audio_part)
                    self.assertEqual(bool(face.image), image_part)

    def test_randomize_exercises_order(self):
        expected = list(EXERCISE_ORDER)
        random.Random(1).shuffle(expected)
        config = load_config(write_deck(tempfile.mkdtemp()))
        shuffled = Session(
            config, settings(), rng=random.Random(1), save_categories=False,
            randomize_exercises=True,
        )
        self.assertEqual(shuffled.exercise_order, expected)
        ordered = Session(
            config, settings(), rng=random.Random(1), save_categories=False,
            randomize_exercises=False,
        )
        self.assertEqual(ordered.exercise_order, list(EXERCISE_ORDER))

    def test_randomize_content_picks_one_mode_per_card(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            audio = root / "answer.mp3"
            audio.write_bytes(b"fake")
            deck = {
                "c": {
                    "enabled": True,
                    "one": {
                        "front": {"text": "Hello", "audio": audio.name},
                        "back": {"text": "Hola", "audio": audio.name},
                        "score": 50,
                    },
                },
            }
            path = root / "deck.json"
            path.write_text(json.dumps(deck), encoding="utf-8")
            data = settings()
            modes = ["text_only", "audio_only"]
            data["exercises"]["anki"]["settings"]["prompt_type"] = list(modes)
            data["exercises"]["anki"]["settings"]["answer_prompt"] = list(modes)

            plain = Session(
                load_config(path), data, rng=random.Random(1), save_categories=False,
                randomize_prompt_content=False, randomize_answer_content=False,
            )
            face = next(
                item for item in plain if isinstance(item, Presentation)
            ).spec.front
            self.assertTrue(face.text and face.audio)

            seen = set()
            for seed in range(12):
                session = Session(
                    load_config(path), data, rng=random.Random(seed),
                    save_categories=False, randomize_prompt_content=True,
                    randomize_answer_content=True,
                )
                face = next(
                    item for item in session if isinstance(item, Presentation)
                ).spec.front
                seen.add((bool(face.text), bool(face.audio)))
            self.assertEqual(seen, {(True, False), (False, True)})

    def test_choose_distractor_sources(self):
        with tempfile.TemporaryDirectory() as directory:
            deck = {
                "a": {
                    "enabled": True,
                    **{
                        key: {
                            "front": {"text": f"F{i}"},
                            "back": {"text": f"B{i}"},
                            "score": score,
                        }
                        for key, i, score in (
                            ("a1", 1, 50), ("a2", 2, 60),
                            ("a3", 3, 70), ("a4", 4, 90),
                        )
                    },
                },
                "b": {
                    "enabled": True,
                    "b1": {
                        "front": {"text": "F5"},
                        "back": {"text": "B5"},
                        "score": 80,
                    },
                },
            }
            path = Path(directory) / "deck.json"
            path.write_text(json.dumps(deck), encoding="utf-8")
            config = load_config(path)
            card = config.card("a2")
            data = settings()
            data["exercises"]["choose"] = {
                "enabled": True,
                "settings": {
                    "prompt_type": ["text_only"],
                    "answer_prompt": ["text_only"],
                    "answer_choices": "5",
                    "other_score": "60-100",
                },
            }
            expected = {
                "deck_wide": {"B1", "B2", "B3", "B4", "B5"},
                "score_filter": {"B2", "B3", "B4", "B5"},
                "current_category": {"B1", "B2", "B3", "B4"},
                "score_band": {"B1", "B2", "B3"},
            }
            for source, texts in expected.items():
                with self.subTest(source=source):
                    session = Session(
                        config, data, rng=random.Random(1), save_categories=False,
                        choose_distractor_source=source,
                    )
                    exercise = session.settings.exercises["choose"]
                    choices, correct = session._choices(
                        exercise, card, "normal", card.back.text or "",
                    )
                    self.assertEqual(set(choices), texts)
                    self.assertEqual(choices[correct], "B2")

    def test_connect_scoring_modes(self):
        def make_deck(count):
            directory = tempfile.mkdtemp()
            cards = {
                f"c{i}": {
                    "front": {"text": f"F{i}"},
                    "back": {"text": f"B{i}"},
                    "score": 50,
                }
                for i in range(count)
            }
            path = Path(directory) / "deck.json"
            path.write_text(
                json.dumps({"deck": {"enabled": True, **cards}}), encoding="utf-8")
            return load_config(path)

        def grades(mode, correct_flags):
            data = connect_settings(2)
            data["exercises"]["connect"]["settings"]["connect_scoring"] = mode
            config = make_deck(len(correct_flags))
            ids = tuple(config.cards)
            presentation = Presentation("connect", object(), ids)
            session = Session(config, data, save_categories=False)
            session.record_connect(
                presentation,
                {card_id: flag for card_id, flag in zip(ids, correct_flags)},
            )
            return {
                card.key: next(
                    grade for grade in SCORE_DELTAS
                    if card.data.get(grade, 0) == 1
                )
                for card in config.cards.values()
            }

        self.assertEqual(
            set(grades("all_or_nothing", [True, True, False]).values()),
            {"impossible"},
        )
        self.assertEqual(
            grades("per_pair", [True, True, False]),
            {"c0": "easy", "c1": "easy", "c2": "impossible"},
        )
        self.assertEqual(
            grades("penalty_only", [True, True, False]),
            {"c0": "easy", "c1": "easy", "c2": "impossible"},
        )
        expected = {
            5: "easy", 4: "light", 3: "medium", 2: "hard", 1: "impossible",
        }
        for correct_count, grade in expected.items():
            with self.subTest(correct_count=correct_count):
                flags = [index < correct_count for index in range(5)]
                self.assertEqual(set(grades("partial_credit", flags).values()), {grade})

    def test_random_direction_counter_preference(self):
        for enabled, expected in ((False, 0), (True, 1)):
            with self.subTest(enabled=enabled):
                data = settings()
                data["exercises"]["anki"]["settings"]["other_direction"] = "random"
                config = load_config(write_deck(tempfile.mkdtemp()))
                session = Session(
                    config, data, rng=random.Random(1), save_categories=False,
                    count_random_direction=enabled,
                )
                list(session)
                card = config.card("one")
                self.assertEqual(card.normal + card.reverse, 10 + expected)

    def test_invalid_distractor_source_falls_back_to_app_default(self):
        session = Session(
            load_config(write_deck(tempfile.mkdtemp())), settings(),
            rng=random.Random(1), save_categories=False,
            choose_distractor_source="unknown",
        )
        self.assertEqual(session.choose_distractor_source, "current_category")

    def test_new_preferences_default_to_enabled(self):
        session = Session(
            load_config(write_deck(tempfile.mkdtemp())), settings(),
            rng=random.Random(1), save_categories=False,
        )
        expected = list(EXERCISE_ORDER)
        random.Random(1).shuffle(expected)
        self.assertEqual(session.exercise_order, expected)
        self.assertTrue(session.randomize_prompt_content)
        self.assertTrue(session.randomize_answer_content)
        self.assertTrue(session.count_random_direction)
        self.assertEqual(session.choose_distractor_source, "current_category")

    def test_randomized_prompt_never_renders_a_blank_face(self):
        path = write_simple_deck(tempfile.mkdtemp(), 4)
        data = settings()
        data["exercises"]["anki"]["settings"].update({
            "prompt_type": ["text_only", "audio_only"],
            "answer_prompt": ["text_only", "audio_only"],
        })
        for seed in range(12):
            with self.subTest(seed=seed):
                session = Session(
                    load_config(path), data, rng=random.Random(seed),
                    save_categories=False, randomize_exercises=False,
                )
                for event in session:
                    if not isinstance(event, Presentation):
                        continue
                    for face in (event.spec.front, event.spec.back):
                        self.assertTrue(face.text or face.audio or face.image)

    def test_randomized_answer_modes_keep_choose_and_write_viable(self):
        path = write_media_deck(tempfile.mkdtemp(), 2)
        for name in ("choose", "write"):
            with self.subTest(exercise=name):
                data = {
                    "global": {"delay": "0", "session": "", "batch": "1", "jitter": "0"},
                    "exercises": {
                        name: {"enabled": True, "settings": {
                            "prompt_type": ["text_only"],
                            "answer_prompt": ["text_only", "audio_only"],
                            "other_direction": "normal",
                            "random_score": "0",
                        }},
                    },
                }
                for seed in range(12):
                    session = Session(
                        load_config(path), data, rng=random.Random(seed),
                        save_categories=False, randomize_exercises=False,
                        randomize_answer_content=True,
                    )
                    events = [event for event in session
                              if isinstance(event, Presentation)]
                    self.assertEqual(len(events), 2)
                    self.assertNotIn(
                        f"{name}: answer must include text", session.warnings)

    def test_connect_pairs_use_each_draws_modes(self):
        path = write_media_deck(tempfile.mkdtemp(), 4)
        data = connect_settings(2)
        data["exercises"]["connect"]["settings"]["prompt_type"] = [
            "text_only", "audio_only",
        ]
        found_both = False
        for seed in range(20):
            session = Session(
                load_config(path), data, rng=random.Random(seed),
                save_categories=False, randomize_exercises=False,
                randomize_prompt_content=True,
            )
            draws = {
                draw.card_id: draw
                for pool in session._pools if pool.settings.name == "connect"
                for draw in pool.draws
            }
            if len({draw.prompt_modes for draw in draws.values()}) < 2:
                continue
            found_both = True
            for event in session:
                if not isinstance(event, Presentation) or event.exercise != "connect":
                    continue
                for pair in event.spec.pairs:
                    parts = {
                        part for mode in draws[pair.card_id].prompt_modes
                        for part in CONTENT_MODES[mode]
                    }
                    self.assertEqual(bool(pair.prompt.text), "text" in parts)
                    self.assertEqual(bool(pair.prompt.audio), "audio" in parts)
        self.assertTrue(found_both)

    def test_presentations_follow_shuffled_exercise_order(self):
        path = write_simple_deck(tempfile.mkdtemp(), 2)
        data = settings()
        data["exercises"]["write"] = {
            "enabled": True,
            "settings": {
                "prompt_type": ["text_only"], "answer_prompt": ["text_only"],
                "other_direction": "normal", "random_score": "0",
            },
        }
        session = Session(
            load_config(path), data, rng=random.Random(1), save_categories=False,
            randomize_exercises=True,
        )
        enabled = [name for name in session.exercise_order
                   if session.settings.exercises[name].enabled]
        self.assertEqual(
            [event.exercise for event in session
             if isinstance(event, Presentation)],
            enabled * 2,
        )

    def test_exercise_shuffle_does_not_change_other_draws(self):
        path = write_media_deck(tempfile.mkdtemp(), 5)
        data = settings()
        data["exercises"]["anki"]["settings"].update({
            "prompt_type": ["text_only", "audio_only"],
            "answer_prompt": ["text_only", "audio_only"],
            "other_direction": "random",
            "random_score": "5",
        })
        data["exercises"]["choose"] = {
            "enabled": True,
            "settings": {
                "prompt_type": ["text_only"],
                "answer_prompt": ["text_only"],
                "other_direction": "normal",
                "random_score": "0",
            },
        }

        def snapshot(shuffle):
            session = Session(
                load_config(path), data, rng=random.Random(2), save_categories=False,
                randomize_exercises=shuffle,
            )
            draws = {}
            presentations = []
            for event in session:
                if isinstance(event, Presentation):
                    presentations.append(event)
                    face = (event.spec.front if event.exercise == "anki"
                            else event.spec.prompt)
                    draws.setdefault(event.exercise, []).append((
                        event.spec.card_id, event.spec.direction,
                        bool(face.text), bool(face.audio),
                    ))
            return (
                session.exercise_order,
                draws,
                [event.exercise for event in presentations],
            )

        ordered_order, ordered_draws, _ = snapshot(False)
        shuffled_order, shuffled_draws, shuffled_events = snapshot(True)
        self.assertEqual(shuffled_draws, ordered_draws)
        enabled = [
            name for name in shuffled_order
            if normalize_settings(data).exercises[name].enabled
        ]
        self.assertEqual(shuffled_events, enabled * 5)


if __name__ == "__main__":
    unittest.main()
