# Dependency Upgrade Repair Crew (DURC)

DURC is an autonomous, AI-driven CI/CD pipeline agent designed to automatically fix breaking code changes caused by automated dependency upgrades. 

When a tool like Dependabot bumps a library to a major new version, it often results in broken APIs and failing tests. DURC operates entirely within the CI environment, analyzing test failures, researching migration paths on the live web, rewriting the broken code, and pushing the verified fixes directly back to the pull request.

### Core Architecture & Workflow
1. **Detection**: GitHub Actions intercepts any Pull Request opened by Dependabot.
2. **Environment Setup**: The pipeline provisions a unified Python/Node.js environment, installing both the agent's dependencies and the target project's dependencies.
3. **Agent Activation**: The CrewAI orchestration script (`cra_poc.py`) boots up a hierarchical team of specialized agents.
4. **Autonomous Repair**: 
   - A Master Agent coordinates the workflow.
   - Specialized worker agents (Python and JavaScript) run the target project's test suite to identify breakages.
   - The agents utilize semantic web search and website scraping to read the official migration guides and changelogs for the upgraded packages.
   - The agents rewrite the source files to adapt to the modern APIs.
   - The test suite is re-run until all tests pass.
5. **Deployment**: The pipeline commits the modified files and force-pushes them back to the Dependabot branch.

### Pipeline & File Structure
- `.github/workflows/durc.yml`: The core GitHub Actions pipeline that listens for Dependabot, provisions Python 3.11 and Node.js, and boots the agent.
- `Agentic_AI_POC_main/cra_poc.py`: The heart of the CrewAI system containing the Master Agent, Python/JS Repair Agents, and custom logging handlers.
- `dummy_project/`: A sandboxed application used exclusively to test the agents. It contains deliberately broken legacy APIs that the agents must repair.

### Agent System Hierarchy

```mermaid
graph TD
    Dependabot[Dependabot PR] -->|Triggers| CI[GitHub Actions durc.yml]
    CI -->|Executes| Orchestrator[Master Orchestration Agent]
    
    Orchestrator -->|Delegates JS Tasks| JSAgent[JavaScript Repair Agent]
    Orchestrator -->|Delegates Python Tasks| PyAgent[Python Repair Agent]
    
    JSAgent -->|Uses| Search[Tavily Search Tool]
    JSAgent -->|Uses| Scraper[Web Scraper Tool]
    JSAgent -->|Runs Tests| JSCommand[Run Target Command Tool]
    JSAgent -->|Modifies| JSFiles[dummy_project/app.js]
    
    PyAgent -->|Uses| Search
    PyAgent -->|Uses| Scraper
    PyAgent -->|Runs Tests| PyCommand[Run Target Command Tool]
    PyAgent -->|Modifies| PyFiles[dummy_project/main.py]
    
    JSFiles --> CI
    PyFiles --> CI
    CI -->|Git Push| Repo[Commit to PR]
```

### Technologies Used

#### AI & Orchestration
- **[CrewAI](https://www.crewai.com/)**: Provides the multi-agent framework and hierarchical process management. It allows the assignment of specific roles (e.g., Python Maintainer, JS Maintainer) to independent sub-agents.
- **Amazon Bedrock (Nova Pro)**: The foundational Large Language Model (`us.amazon.nova-pro-v1:0`) that powers the agents' reasoning, code generation, and decision-making capabilities.

#### Tools & Research
- **[Tavily Search API](https://tavily.com/)**: Enables the agents to perform semantic web searches specifically optimized for LLMs to find GitHub issues, StackOverflow discussions, and library changelogs.
- **CrewAI Tools (`ScrapeWebsiteTool`)**: Allows the agents to drill down into the URLs discovered by Tavily, scraping the full text of migration guides to extract exact, modern syntax requirements.
- **CrewAI Tools (`FileReadTool` / `FileWriterTool`)**: Grants the agents read/write access to the repository's source code.

#### Infrastructure & CI/CD
- **GitHub Actions**: The automation backbone that listens for `pull_request` events, provisions the Ubuntu runners, manages secrets securely, and executes git commands.
- **Python (Pytest) & Node.js (npm)**: The execution environments used by the agents to validate their own work via unit tests.
