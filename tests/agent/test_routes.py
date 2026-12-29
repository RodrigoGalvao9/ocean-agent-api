import pytest

from src.agent.refiner import deterministic_refinement, refine_question


@pytest.mark.parametrize(
    "question",
    [
        "Compare a maré em Recife e Santos",
        "Qual a diferença entre preamar e baixamar?",
        "Maré em Santos versus Recife",
        "Santos vs Recife: onde o mar está melhor?",
        "Qual a maré em Santos x Recife?",
    ],
)
def test_comparisons_are_complex(question):
    assert deterministic_refinement(question).route == "complex"


@pytest.mark.parametrize(
    "question",
    [
        # Each of these used to be misrouted as "complex" by a loose marker.
        "Qual a maré em Santos entre 10h e 12h?",
        "Qual o primeiro horário de preamar em Santos?",
        "Como está o mar em Santos, plano x do passeio?",
        "O defeso da lagosta começa no primeiro de dezembro?",
    ],
)
def test_loose_markers_no_longer_force_complex(question):
    assert deterministic_refinement(question).route != "complex"


@pytest.mark.parametrize(
    "question",
    [
        "O que é preamar?",
        "o que significa baixamar",
        "Explique como funciona a maré",
        "Qual o conceito de defeso?",
        "oque é maré de sizígia",
    ],
)
def test_definition_questions_are_knowledge(question):
    assert deterministic_refinement(question).route == "knowledge"


@pytest.mark.parametrize(
    "question",
    [
        "O que esperar do mar amanhã em Recife?",
        "O que você acha da maré em Santos hoje?",
        "Qual a maré em Santos?",
        "como esta o mar em Recife",  # no accents
        "Ventos fortes em Paranaguá hoje?",
        "Posso pescar lagosta agora?",
    ],
)
def test_live_data_questions_stay_live_data(question):
    assert deterministic_refinement(question).route == "live_data"


@pytest.mark.parametrize(
    "question",
    [
        "Tem marina perto de Paraty?",  # "mar" inside another word
        "Quero amarrar o barco",
        "Bom dia!",
    ],
)
def test_words_containing_mar_do_not_match_live_data(question):
    assert deterministic_refinement(question).route == "simple"


class _FailingLLM:
    def with_structured_output(self, _schema):
        return self

    async def ainvoke(self, *_args, **_kwargs):
        raise TimeoutError("refiner down")


async def test_refiner_failure_derives_the_route_from_the_rules():
    complex_result = await refine_question(_FailingLLM(), "Compare a maré em Santos e Recife")
    assert complex_result.route == "complex"
    assert complex_result.refined_query == "Compare a maré em Santos e Recife"

    knowledge_result = await refine_question(_FailingLLM(), "O que é preamar?")
    assert knowledge_result.route == "knowledge"

    simple_result = await refine_question(_FailingLLM(), "Bom dia!")
    assert simple_result.route == "simple"
