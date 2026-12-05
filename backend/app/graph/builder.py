"""Central LangGraph builder compiling the Phase 1 + Phase 2 stateful workflow."""

from langgraph.checkpoint.base import BaseCheckpointSaver
from langgraph.graph import StateGraph
from langgraph.graph.state import CompiledStateGraph

from app.core.config import Settings
from app.database.mongodb import MongoDBManager, mongodb_manager
from app.database.repositories.analysis_repository import AnalysisRepository
from app.database.repositories.site_model_repository import SiteModelRepository
from app.database.repositories.thread_repository import ThreadRepository
from app.graph.edges import register_workflow_edges
from app.graph.nodes import make_nodes
from app.graph.state import AgentState
from app.graph.subgraphs.analysis_subgraph import build_analysis_subgraph
from app.services.crawler_service import CrawlerService
from app.services.github_service import GitHubService
from app.services.llm_service import LLMService
from app.services.page_classifier_service import PageClassifierService
from app.services.repo_analyzer_service import RepoAnalyzerService
from app.services.site_model_service import SiteModelService
from app.services.sitemap_service import SitemapService


def build_cms_workflow_graph(
    *,
    checkpointer: BaseCheckpointSaver | None = None,
    llm_service: LLMService | None = None,
    github_service: GitHubService | None = None,
    db_manager: MongoDBManager | None = None,
    sitemap_service: SitemapService | None = None,
    crawler_service: CrawlerService | None = None,
    repo_analyzer_service: RepoAnalyzerService | None = None,
    site_model_service: SiteModelService | None = None,
    analysis_subgraph: CompiledStateGraph | None = None,
    settings: Settings | None = None,
) -> CompiledStateGraph:
    """Construct and compile the central LangGraph state machine with Phase 2 analysis_subgraph."""
    llm = llm_service or LLMService(settings=settings)
    github = github_service or GitHubService(settings=settings)
    active_db = db_manager or mongodb_manager

    analysis_repo = AnalysisRepository(active_db)
    site_model_repo = SiteModelRepository(active_db)
    thread_repo = ThreadRepository(active_db)

    active_subgraph = analysis_subgraph or build_analysis_subgraph(
        analysis_repo=analysis_repo,
        thread_repo=thread_repo,
        sitemap_service=sitemap_service or SitemapService(),
        crawler_service=crawler_service
        or CrawlerService(
            analysis_repo=analysis_repo,
            classifier=PageClassifierService(llm_service=llm),
            settings=settings,
        ),
        repo_analyzer_service=repo_analyzer_service
        or RepoAnalyzerService(
            github_service=github,
            analysis_repo=analysis_repo,
            settings=settings,
        ),
        site_model_service=site_model_service
        or SiteModelService(
            analysis_repo=analysis_repo,
            site_model_repo=site_model_repo,
        ),
    )

    builder = StateGraph(AgentState)
    for node_name, node_fn in make_nodes(llm_service=llm, github_service=github).items():
        builder.add_node(node_name, node_fn)
    builder.add_node("analysis_subgraph", active_subgraph)

    register_workflow_edges(builder)
    return builder.compile(checkpointer=checkpointer)
