"""
Tests for topic matching, memory and the coordinator's decisions
"""
import os
import subprocess
import sys

import pytest

from agents.coordinator import Coordinator
from memory.knowledge_base import KNOWLEDGE_DB
from memory.topics import _ALIASES, find_topics
from memory.vector_store import VectorStore

CNN = "convolutional neural networks"
RNN = "recurrent neural networks"


@pytest.fixture
def coordinator():
    return Coordinator()


def plan_for(coordinator, query):
    complexity = coordinator._analyze_complexity(query)
    return coordinator._create_execution_plan(query, complexity, {})


@pytest.mark.parametrize("text, expected", [
    ("What is a CNN?", [CNN]),
    ("Explain RNNs", [RNN]),
    ("How does RL work?", ["reinforcement learning"]),
    ("Compare convolutional neural networks and recurrent neural networks", [CNN, RNN]),
    ("What are the main types of neural networks?", ["neural networks"]),
    ("transformer architectures", ["transformer architecture", "transformers"]),
    ("early history of the world wide web", []),
    ("Show me HTML basics", []),
])
def test_topics_match_whole_words(text, expected):
    assert find_topics(text) == expected


def test_every_alias_points_to_a_known_topic():
    assert {topic for topics in _ALIASES.values() for topic in topics} == set(KNOWLEDGE_DB)


def test_vectors_are_the_same_in_every_process():
    code = (
        "from memory.vector_store import VectorStore;"
        "print(VectorStore().text_to_vector('neural networks').nonzero()[0].tolist())"
    )
    outputs = {
        subprocess.run(
            [sys.executable, "-c", code], env={**os.environ, "PYTHONHASHSEED": seed},
            capture_output=True, text=True, check=True
        ).stdout
        for seed in ("1", "2")
    }
    assert len(outputs) == 1


def test_vector_search_ranks_the_closest_text_first():
    store = VectorStore()
    assert store.search("anything") == []
    store.add("a", "convolutional networks for images")
    store.add("b", "rewards and policies")
    results = store.search("images with convolutional networks", top_k=5)
    assert [memory_id for memory_id, _ in results] == ["a", "b"]
    assert results[0][1] == pytest.approx(1.0)


@pytest.mark.parametrize("query, expected", [
    ("What is deep learning?", "simple"),
    ("Show me machine learning", "simple"),  # "show" contains "how"
    ("Explain deep learning", "medium"),
    ("Compare CNNs and RNNs", "complex"),
    ("What did we discuss earlier?", "simple"),
])
def test_complexity(coordinator, query, expected):
    assert coordinator._analyze_complexity(query) == expected


def test_comparison_researches_both_sides_and_uses_the_question(coordinator):
    query = "Compare CNNs and RNNs and recommend which is better for "
    assert [step.get("topic") for step in plan_for(coordinator, query)] == [CNN, RNN, None]
    assert f"Recommendation: {CNN}" in coordinator.process_query(query + "image processing.")
    assert f"Recommendation: {RNN}" in coordinator.process_query(query + "sequential data.")
    assert "do not clearly favour" in coordinator.process_query(query + "knitting.")


def test_each_requested_analysis_gets_a_step(coordinator):
    query = "Research reinforcement learning, analyze its methodologies, and identify challenges."
    plan = plan_for(coordinator, query)
    assert [step.get("analysis_type") for step in plan] == [None, "methodology", "challenges"]
    answer = coordinator.process_query(query)
    assert "DQN" in answer and "Challenges" in answer.replace("challenges", "Challenges")


def test_no_topic_is_listed_twice(coordinator):
    answer = coordinator.process_query("Explain transformer architectures")
    assert answer.count(". Transformers:") == 1


def test_unknown_topics_are_admitted(coordinator):
    answer = coordinator.process_query("What is a banana?")
    assert answer.startswith("I don't have information about that.")
    assert coordinator.memory_agent.knowledge_base == {}


def test_a_repeated_simple_question_is_answered_from_memory(coordinator):
    first = coordinator.process_query("What is deep learning?")
    assert coordinator.execution_plan[0]["agent"] == "ResearchAgent"
    second = coordinator.process_query("What is deep learning?")
    assert [step["action"] for step in coordinator.execution_plan] == ["recall_knowledge"]
    assert KNOWLEDGE_DB["deep learning"]["details"] in first
    assert KNOWLEDGE_DB["deep learning"]["details"] in second


def test_a_new_topic_is_researched_even_with_related_memories(coordinator):
    coordinator.process_query("What is deep learning?")
    coordinator.process_query("What is machine learning?")
    assert coordinator.execution_plan[0]["agent"] == "ResearchAgent"


def test_memory_questions_return_the_matching_conversation(coordinator):
    assert "don't have any relevant" in coordinator.process_query("What did we discuss earlier?")
    coordinator = Coordinator()
    coordinator.process_query("What is a CNN?")
    coordinator.process_query("What is reinforcement learning?")
    answer = coordinator.process_query("What did we discuss about reinforcement learning earlier?")
    assert "You asked: What is reinforcement learning?" in answer
    assert "You asked: What is a CNN?" not in answer


def test_unrelated_memories_are_not_called_a_previous_discussion(coordinator):
    coordinator.process_query("What is a CNN?")
    answer = coordinator.process_query("Explain reinforcement learning")
    assert "Building on our previous discussion" not in answer


def test_a_failing_agent_does_not_stop_the_answer(coordinator, monkeypatch):
    def fail(message):
        raise RuntimeError("broken")

    monkeypatch.setattr(coordinator.analysis_agent, "process_message", fail)
    assert "Convolutional" in coordinator.process_query("Explain CNNs")
