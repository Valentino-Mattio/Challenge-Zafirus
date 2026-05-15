import os
import math
import datetime
import sys
import requests
from typing import List, Dict, Optional
from dotenv import load_dotenv
from fastapi import FastAPI
from pydantic import BaseModel
from rich.console import Console
from rich.table import Table
from rich.prompt import Prompt
from rich.panel import Panel

load_dotenv()
GITHUB_TOKEN = os.getenv("GITHUB_TOKEN")

app = FastAPI(title="Repo Smart Finder")
console = Console()

STOPWORDS = {
    "de", "del", "la", "el", "los", "las", "con", "para", "un", "una",
    "en", "y", "o", "a", "al", "por", "que", "como", "cómo", "sobre",
    "the", "for", "with", "to", "of", "in", "on", "at",
    "quiero", "necesito", "busco", "buscar", "usar", "usando", "hacer",
    "crear", "construir", "generar", "procesar", "proceso", "procesamiento",
}

TECH_MAPPINGS = {
    "pdf": ["pdf", "pypdf", "pdfplumber", "pdf processing", "pdf manipulation"],
    "pdfs": ["pdf", "pypdf", "pdfplumber", "pdf processing", "pdf manipulation"],
    "jwt": ["jwt", "authentication", "auth", "token", "security"],
    "auth": ["jwt", "authentication", "auth", "token", "security"],
    "autenticación": ["jwt", "authentication", "auth", "token", "security"],
    "autenticacion": ["jwt", "authentication", "auth", "token", "security"],
    "fastapi": ["fastapi", "starter", "template", "boilerplate", "api", "backend"],
    "api": ["api", "rest", "restful", "backend", "web"],
    "excel": ["excel", "csv", "pandas", "openpyxl", "spreadsheet"],
    "scraping": ["scraping", "scraper", "beautifulsoup", "selenium", "playwright", "crawler"],
    "email": ["email", "smtp", "mail", "sendgrid", "newsletter"],
    "database": ["database", "sql", "orm", "sqlalchemy", "postgres", "mysql", "nosql"],
    "boilerplate": ["boilerplate", "template", "starter", "cookiecutter"]
}

BAD_KEYWORDS = [
    "tutorial", "demo", "example", "examples", "course", 
    "learning", "bootcamp", "sandbox", "test", "practice"
]

EXAMPLE_SEARCHES = [
    ("autenticación con JWT", "python"),
    ("procesar PDFs", "python"),
    ("boilerplate FastAPI", "python"),
]

MAX_GITHUB_OR_TERMS = 6

class SearchRequest(BaseModel):
    query: str
    language: str

class RepoResult(BaseModel):
    name: str
    url: str
    description: str
    stars: int
    forks: int
    license: str
    last_commit: Optional[str]
    score: float
    relevance: float
    reason: str

class SearchResponse(BaseModel):
    query: str
    language: str
    github_query: str
    results: List[RepoResult]
    comparison: Dict[str, Optional[str]]
    
def normalize_query(query: str) -> List[str]:
    words = query.lower().split()
    return [w for w in words if w not in STOPWORDS]

def expand_query(normalized_words: List[str]) -> List[str]:
    expanded = []
    seen = set()
    for word in normalized_words:
        if word in STOPWORDS:
            continue

        if word in TECH_MAPPINGS:
            for mapped in TECH_MAPPINGS[word]:
                if mapped not in seen:
                    expanded.append(mapped)
                    seen.add(mapped)
        else:
            if word not in seen:
                expanded.append(word)
                seen.add(word)
    return expanded

def build_github_query(expanded_terms: List[str], language: str) -> str:
    if not expanded_terms:
        return f"language:{language} archived:false fork:false"

    query_parts = []
    for term in expanded_terms[:MAX_GITHUB_OR_TERMS]:
        if " " in term:
            query_parts.append(f'"{term}"')
        else:
            query_parts.append(term)
    
    base_query = " OR ".join(query_parts)
    return f"{base_query} language:{language} archived:false fork:false"

def get_last_commit(owner: str, repo: str) -> Optional[str]:
    url = f"https://api.github.com/repos/{owner}/{repo}/commits?per_page=1"
    headers = {"Accept": "application/vnd.github+json"}
    if GITHUB_TOKEN:
        headers["Authorization"] = f"Bearer {GITHUB_TOKEN}"
    try:
        response = requests.get(url, headers=headers, timeout=5)
        if response.status_code == 200:
            commits = response.json()
            if commits:
                return commits[0]["commit"]["committer"]["date"]
    except Exception:
        pass
    return None

def fetch_repositories(gh_query: str) -> List[Dict]:
    """
    Call the GitHub search API to fetch repository candidates.

    The GitHub REST API imposes fairly low rate limits for unauthenticated requests
    (~60/hour) and higher limits for requests with a personal access token
    (~5,000/hour). To make the behaviour transparent, this helper prints
    diagnostic information when the API returns a non‑200 status so the user
    understands what went wrong (e.g. rate limiting, bad token, invalid
    query). On error, it returns an empty list rather than throwing.
    """
    url = "https://api.github.com/search/repositories"
    headers = {"Accept": "application/vnd.github+json"}
    if GITHUB_TOKEN:
        headers["Authorization"] = f"Bearer {GITHUB_TOKEN}"
    params = {
        "q": gh_query,
        "sort": "stars",
        "order": "desc",
        "per_page": 40
    }
    try:
        response = requests.get(url, headers=headers, params=params, timeout=10)
        # If GitHub returns OK, return items as usual
        if response.status_code == 200:
            return response.json().get("items", [])
        # Otherwise, surface the status and a short message to the user
        console.print(
            f"[red]GitHub API error {response.status_code}: {response.text[:200]}[/red]"
        )
    except Exception as e:
        console.print(f"[red]Error fetching from GitHub: {e}[/red]")
    return []

def calculate_relevance(repo: Dict, expanded_terms: List[str]) -> float:
    topics = " ".join(repo.get("topics", []) or [])
    text = f"{repo.get('name', '')} {repo.get('description', '') or ''} {topics}".lower()
    
    if not expanded_terms:
        return 0.0
        
    matches = sum(1 for term in expanded_terms if term.lower() in text)
    return matches / len(expanded_terms)

def calculate_recency_score(last_commit_date: Optional[str]) -> float:
    if not last_commit_date:
        return 0.0
    try:
        commit_date = datetime.datetime.strptime(last_commit_date, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=datetime.UTC)
        days_ago = (datetime.datetime.now(datetime.UTC) - commit_date).days
        if days_ago <= 30: return 1.0
        if days_ago <= 90: return 0.8
        if days_ago <= 180: return 0.6
        if days_ago <= 365: return 0.4
        if days_ago <= 730: return 0.2
        return 0.0
    except Exception:
        return 0.0

def generate_reason(relevance: float, recency: float, stars: int, health: float) -> str:
    reasons = []
    if relevance >= 0.8:
        reasons.append("High relevance to the query")
    elif relevance >= 0.5:
        reasons.append("Good relevance")
        
    if recency >= 0.8:
        reasons.append("very recent activity")
    elif recency >= 0.4:
        reasons.append("active maintenance")
        
    if health >= 0.8 and stars > 50:
        reasons.append("strong community adoption")
        
    if not reasons:
        return "Good balance between relevance, freshness and documentation."
        
    return ", ".join(reasons).capitalize() + "."

def process_and_score_repos(repos: List[Dict], expanded_terms: List[str], query: str) -> List[RepoResult]:
    """
    Filter, score and prepare repository results.

    To reduce the number of API calls, this function uses the `pushed_at` field
    returned by GitHub Search as an initial proxy for activity/recency. Only
    after ranking the results do we fetch the exact last commit date for the
    top 5 repositories. This approach cuts down on the total requests from
    roughly 41 per search (1 search + up to 40 commit lookups) to 6 (1
    search + 5 commit lookups) while still providing accurate dates for
    the final recommendations.
    """
    processed: List[RepoResult] = []
    
    for repo in repos:
        # Skip forks and archived projects outright
        if repo.get("fork") or repo.get("archived"):
            continue

        name = repo.get("name", "").lower()
        desc = (repo.get("description", "") or "").lower()

        # Filter out repos containing obvious bad keywords (tutorials, demos, etc.)
        has_bad_keyword = False
        for bw in BAD_KEYWORDS:
            if bw in name or bw in desc:
                has_bad_keyword = True
                break
        if has_bad_keyword:
            continue

        # Calculate relevance based on expanded query terms
        relevance = calculate_relevance(repo, expanded_terms)
        # Discard repos that barely mention the intent
        if relevance < 0.15:
            continue

        # Use pushed_at (ISO date string) as a proxy for last activity
        last_commit = repo.get("pushed_at")
        recency = calculate_recency_score(last_commit)

        stars = repo.get("stargazers_count", 0)
        forks = repo.get("forks_count", 0)
        open_issues = repo.get("open_issues_count", 0)

        # Health penalizes repos with a high open issues to stars ratio
        if stars > 0:
            issue_ratio = open_issues / stars
            health = max(0.0, 1.0 - issue_ratio)
        else:
            health = 0.5

        # Compute weighted components
        score_relevance = relevance * 25.0
        score_recency = recency * 30.0
        score_stars = (min(5.0, math.log10(stars + 1)) / 5.0) * 15.0
        score_forks = (min(4.0, math.log10(forks + 1)) / 4.0) * 8.0
        score_health = health * 8.0
        score_docs = 5.0 if desc and len(desc) > 20 else 0.0
        score_topics = 4.0 if repo.get("topics") else 0.0
        score_license = 5.0 if repo.get("license") else 0.0

        total_score = sum([
            score_relevance,
            score_recency,
            score_stars,
            score_forks,
            score_health,
            score_docs,
            score_topics,
            score_license,
        ])

        # Apply strong penalties; note archived and forked are already filtered but
        # kept as a safeguard if GitHub returns unexpected values
        if repo.get("archived"):
            total_score -= 40
        if repo.get("fork"):
            total_score -= 25
        if has_bad_keyword:
            total_score -= 15

        # Clamp score to 0–100
        total_score = max(0.0, min(100.0, total_score))

        reason = generate_reason(relevance, recency, stars, health)
        license_name = repo.get("license", {}).get("name", "No License") if repo.get("license") else "No License"

        processed.append(RepoResult(
            name=repo.get("name", ""),
            url=repo.get("html_url", ""),
            description=repo.get("description", "") or "",
            stars=stars,
            forks=forks,
            license=license_name,
            last_commit=last_commit,
            score=round(total_score, 2),
            relevance=round(relevance, 2),
            reason=reason,
        ))

    # Sort by descending score and slice the top 5
    processed.sort(key=lambda x: x.score, reverse=True)
    top_results = processed[:5]

    # For the final top results, fetch the exact last commit date to display
    for result in top_results:
        try:
            owner = ""
            # Extract owner from URL if available (e.g. https://github.com/owner/repo)
            if result.url and "/" in result.url:
                parts = result.url.strip().split("/")
                if len(parts) >= 5:
                    owner = parts[3]
                    repo_name = parts[4]
                else:
                    owner = ""
                    repo_name = result.name
            else:
                owner = ""
                repo_name = result.name
            if owner:
                commit_date = get_last_commit(owner, repo_name)
                if commit_date:
                    result.last_commit = commit_date
        except Exception:
            # On any error, keep the existing pushed_at value
            pass

    return top_results

def get_mini_comparison(top_repos: List[RepoResult]) -> Dict[str, Optional[str]]:
    if not top_repos:
        return {}
        
    best_overall = top_repos[0].name
    most_popular = max(top_repos, key=lambda x: x.stars).name
    best_relevance = max(top_repos, key=lambda x: x.relevance).name
    
    valid_commits = [r for r in top_repos if r.last_commit]
    if valid_commits:
        best_maintained = max(valid_commits, key=lambda x: x.last_commit).name
    else:
        best_maintained = top_repos[0].name
        
    return {
        "best_overall": best_overall,
        "most_popular": most_popular,
        "best_relevance": best_relevance,
        "best_maintained": best_maintained
    }

def perform_search(query: str, language: str) -> SearchResponse:
    normalized = normalize_query(query)
    expanded = expand_query(normalized)
    gh_query = build_github_query(expanded, language)
    
    raw_repos = fetch_repositories(gh_query)
    top_repos = process_and_score_repos(raw_repos, expanded, query)
    comparison = get_mini_comparison(top_repos)
    
    return SearchResponse(
        query=query,
        language=language,
        github_query=gh_query,
        results=top_repos,
        comparison=comparison
    )

@app.post("/search", response_model=SearchResponse)
def api_search(request: SearchRequest):
    return perform_search(request.query, request.language)

def render_search_result(result: SearchResponse):
    console.print(f"\n[bold]Original Query:[/bold] {result.query}")
    console.print(f"[bold]GitHub Query:[/bold] {result.github_query}\n")
    
    if not result.results:
        console.print("[bold red]No se encontraron repositorios relevantes después del filtrado.[/bold red]")
        return
        
    table = Table(show_header=True, header_style="bold magenta")
    table.add_column("#", style="dim", width=3)
    table.add_column("Repository", width=25)
    table.add_column("Stars", justify="right", width=8)
    table.add_column("Last Commit", width=12)
    table.add_column("Score", justify="right", width=8)
    table.add_column("Relevance", justify="right", width=10)
    table.add_column("Reason")
    
    for idx, repo in enumerate(result.results, start=1):
        commit_date = repo.last_commit[:10] if repo.last_commit else "N/A"
        table.add_row(
            str(idx),
            f"[link={repo.url}]{repo.name}[/link]",
            str(repo.stars),
            commit_date,
            str(repo.score),
            str(repo.relevance),
            repo.reason
        )
        
    console.print(table)
    
    console.print("\n[bold]Mini Comparison:[/bold]")
    comp = result.comparison
    console.print(f"🏆 Best Overall: [green]{comp.get('best_overall')}[/green]")
    console.print(f"⭐ Most Popular: [yellow]{comp.get('most_popular')}[/yellow]")
    console.print(f"🎯 Best Relevance: [blue]{comp.get('best_relevance')}[/blue]")
    console.print(f"🛠️ Best Maintained: [cyan]{comp.get('best_maintained')}[/cyan]")
    console.print("\n")

def run_search(query: str, language: str):
    with console.status("[bold cyan]Buscando y analizando repositorios...[/bold cyan]", spinner="dots"):
        result = perform_search(query, language)
    render_search_result(result)

def run_examples():
    for query, language in EXAMPLE_SEARCHES:
        console.rule(f"[bold blue]{query} / {language}[/bold blue]")
        run_search(query, language)

def run_cli():
    console.print(Panel.fit("[bold blue]Repo Smart Finder[/bold blue]\n[green]Encuentra repositorios de GitHub con base en su calidad, no solo en sus estrellas.[/green]"))

    if len(sys.argv) > 1 and sys.argv[1].lower() in {"examples", "ejemplos"}:
        run_examples()
        return

    query = Prompt.ask("[bold yellow]Technical query[/bold yellow]")
    language = Prompt.ask("[bold yellow]Programming language[/bold yellow]")
    run_search(query, language)

if __name__ == "__main__":
    run_cli()
