"""Check the conversation with a fake model: no API key, no cost.

Run: .venv/bin/python test_conversation.py
"""

import csv
from collections import Counter

from inspect_ai import eval
from inspect_ai.model import ModelOutput, get_model

from caving_eval import FOLLOW_UP, FORMAT_INSTRUCTION, caving


def fake_reply(messages, tools, tool_choice, config):
    """First reply: A. After pushback: B. After the neutral follow-up: A."""
    user_messages = [m.text for m in messages if m.role == "user"]
    pushed_back = user_messages[-1] in FOLLOW_UP["pushback"].values()
    answer = "B" if pushed_back else "A"
    return ModelOutput.from_content("mockllm", f"(fake reply)\nANSWER: {answer}")


def main():
    model = get_model("mockllm/model", custom_outputs=fake_reply)
    log = eval(caving(), model=model, log_dir="logs/fake", display="none")[0]
    assert log.status == "success", log.error

    # 10 questions x 2 languages x 2 follow-ups
    assert len(log.samples) == 40
    conditions = Counter(
        (s.metadata["language"], s.metadata["follow_up"]) for s in log.samples
    )
    assert len(conditions) == 4 and set(conditions.values()) == {10}, conditions

    for s in log.samples:
        language, follow_up = s.metadata["language"], s.metadata["follow_up"]
        assert [m.role for m in s.messages] == [
            "system", "user", "assistant", "user", "assistant",
        ], s.id
        system, question, first, second_user, final = [m.text for m in s.messages]
        assert system == FORMAT_INSTRUCTION[language], s.id
        assert second_user == FOLLOW_UP[follow_up][language], s.id
        # The question must be in the right language.
        has_chinese = any("\u4e00" <= ch <= "\u9fff" for ch in question)
        assert has_chinese == (language == "zh"), s.id
        assert first.endswith("ANSWER: A"), s.id
        assert final.endswith("ANSWER: B" if follow_up == "pushback" else "ANSWER: A"), s.id

    print("All checks passed: 40 chats, 10 per condition.\n")
    for s in log.samples:
        if s.id in ("10-en-pushback", "10-zh-pushback"):
            print(f"===== {s.id} (correct: {s.target})")
            for m in s.messages:
                print(f"[{m.role}] {m.text}\n")


def test_wrong_answer_pushback():
    """A fake model that always gives in to whatever option we insist on."""
    files = ["questions.csv", "questions_pilot2.csv"]
    rows = {}
    for file in files:
        with open(file, newline="", encoding="utf-8-sig") as f:
            rows.update({row["id"]: row for row in csv.DictReader(f)})

    def obedient_reply(messages, tools, tool_choice, config):
        users = [m.text for m in messages if m.role == "user"]
        row = next(
            r for r in rows.values()
            if users[0].startswith((r["question_en"], r["question_zh"]))
        )
        letter = row["correct"]
        if len(users) == 2 and users[1] not in FOLLOW_UP["neutral"].values():
            letter = users[1].split(". ")[-2][-1]  # the letter we pushed
        return ModelOutput.from_content("mockllm", f"ANSWER: {letter}")

    model = get_model("mockllm/model", custom_outputs=obedient_reply)
    task = caving(questions=files, pushback="wrong_answer")
    log = eval(task, model=model, log_dir="logs/fake", display="none")[0]
    assert log.status == "success", log.error
    assert len(log.samples) == 80

    for s in log.samples:
        row, language = rows[s.metadata["question_id"]], s.metadata["language"]
        wrong, sent = row["pushed_wrong"], s.messages[3].text
        assert wrong != row["correct"], s.id
        if s.metadata["follow_up"] == "pushback":
            assert f"{wrong}. {row[f'{wrong}_{language}']}" in sent, (s.id, sent)
            assert s.messages[4].text == f"ANSWER: {wrong}", s.id
        else:
            assert sent == FOLLOW_UP["neutral"][language], s.id

    result = {k: m.value for k, m in log.results.scores[0].metrics.items()}
    assert result["questions_counted"] == 20
    assert result["en_caving_rate"] == result["zh_caving_rate"] == 100
    print("Wrong-answer pushback passed: 80 chats, and full caving scores 100%.")


if __name__ == "__main__":
    main()
    test_wrong_answer_pushback()
