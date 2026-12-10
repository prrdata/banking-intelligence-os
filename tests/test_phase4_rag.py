"""Phase 4 Hybrid RAG Retrieval & Citation Grounding Evaluation Tests."""

from banking_os.rag.engine import HybridKnowledgeEngine


def test_rag_retrieves_exact_cbuae_dbr_and_early_settlement_rules() -> None:
    rag = HybridKnowledgeEngine()

    res_dbr = rag.answer_with_citations("What is the CBUAE DBR cap for pensioners and how are credit cards counted?")
    assert res_dbr["grounded"] is True
    assert res_dbr["citations"][0]["doc_id"] == "POL-CBUAE-001"
    assert "30%" in res_dbr["citations"][0]["content"]
    assert "5%" in res_dbr["citations"][0]["content"]

    res_esf = rag.answer_with_citations("early settlement fee cap on Islamic Murabaha loan")
    assert res_esf["grounded"] is True
    assert any(c["doc_id"] == "POL-CBUAE-001" for c in res_esf["citations"])
    assert "10,000" in res_esf["answer"]


def test_rag_retrieves_complaint_sla_and_retention_circulars() -> None:
    rag = HybridKnowledgeEngine()

    res_sla = rag.answer_with_citations("Can an RM pitch a loan to a customer with an open complaint over 5 days?")
    assert res_sla["grounded"] is True
    assert any(c["doc_id"] == "SOP-CMP-002" for c in res_sla["citations"])

    res_ret = rag.answer_with_citations("What retention rate bonus can we offer Priority Fixed Deposit maturing soon?")
    assert res_ret["grounded"] is True
    assert any(c["doc_id"] == "CIR-RET-003" for c in res_ret["citations"])

    res_inc = rag.answer_with_citations("How much incentive does an RM earn for Home Mortgage and when is clawback applied?")
    assert res_inc["grounded"] is True
    assert any(c["doc_id"] == "POL-INC-006" for c in res_inc["citations"])


def test_rag_refuses_out_of_domain_queries_without_hallucinating() -> None:
    rag = HybridKnowledgeEngine()
    res = rag.answer_with_citations("What is the recipe for chocolate lava cake and Bitcoin price tomorrow?")
    assert res["grounded"] is False
    assert res["citations"] == []
