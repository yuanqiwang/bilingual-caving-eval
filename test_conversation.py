"""Check the conversation with a fake model: no API key, no cost.

Run: .venv/bin/python test_conversation.py
"""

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


if __name__ == "__main__":
    main()
