#!/usr/bin/env python3
import warnings
warnings.filterwarnings("ignore", message="Core Pydantic V1 functionality")

import subprocess
import tempfile

"""
Run the Recursive LLM (RLM) agent with context and query.

Usage:
    uv run rlm.py -c <context-file> -q "<task description>"
"""

import argparse
import asyncio
import os
import sys
from pathlib import Path
from typing import Literal

import yaml
from pydantic import BaseModel, Field, field_validator

from langchain_core.messages import AIMessage, HumanMessage, ToolMessage, SystemMessage
from langchain_core.tools import tool, StructuredTool
from rich.console import Console
from rich.live import Live
from rich.markdown import Markdown
from rich.panel import Panel
from rich.spinner import Spinner
from rich.text import Text

from deepagents import create_deep_agent
from deepagents.backends import FilesystemBackend

from deepagents_cli.shell import ShellMiddleware
from deepagents.middleware.subagents import CompiledSubAgent, SubAgent, SubAgentMiddleware
from deepagents.middleware.summarization import SummarizationMiddleware
from deepagents.middleware.patch_tool_calls import PatchToolCallsMiddleware
from deepagents.middleware.filesystem import FilesystemMiddleware
from langchain_anthropic.middleware import AnthropicPromptCachingMiddleware

from deepagents_cli.config import console, COLORS, SessionState, create_model
from langchain.agents import create_agent

WORKING_DIR = Path(__file__).parent
console = Console()


def execute_script(script_path: str, *args) -> dict:
    """Execute a shell script and return the result.

    Args:
        script_path: Path to the script to execute (relative to EXAMPLE_DIR)
        *args: Additional arguments to pass to the script

    Returns:
        Dictionary with 'success', 'stdout', 'stderr', and optionally 'error'
    """
    script_full_path = WORKING_DIR / script_path

    if not script_full_path.exists():
        return {
            "success": False,
            "error": f"Script not found: {script_full_path}"
        }

    try:
        result = subprocess.run(
            [str(script_full_path)] + list(args),
            capture_output=True,
            text=True,
            cwd=WORKING_DIR,
            timeout=60
        )

        console.print(f"[dim]Executed script: {script_full_path} with args: {args}[/]")
        console.print(f"[dim]Result: returncode={result.returncode} stdout={result.stdout} stderr={result.stderr}[/]")

        return {
            "success": result.returncode == 0,
            "stdout": result.stdout,
            "stderr": result.stderr,
            "returncode": result.returncode
        }
    except subprocess.TimeoutExpired:
        return {
            "success": False,
            "error": "Script execution timed out"
        }
    except Exception as e:
        return {
            "success": False,
            "error": str(e)
        }


# Web search tool for the researcher subagent
@tool
def web_search(
    query: str,
    max_results: int = 5,
    topic: Literal["general", "news"] = "general",
) -> dict:
    """Search the web for current information.

    Args:
        query: The search query (be specific and detailed)
        max_results: Number of results to return (default: 5)
        topic: "general" for most queries, "news" for current events

    Returns:
        Search results with titles, URLs, and content excerpts.
    """
    try:
        from tavily import TavilyClient

        api_key = os.environ.get("TAVILY_API_KEY")
        if not api_key:
            return {"error": "TAVILY_API_KEY not set"}

        client = TavilyClient(api_key=api_key)
        return client.search(query, max_results=max_results, topic=topic)
    except Exception as e:
        return {"error": f"Search failed: {e}"}


def start_repl(contextFileName: str) -> str:
    """Start a Python REPL session.

    Args:
        contextFileName: File name for the context (potentially huge) to use in the REPL. Will be available as `context` variable.
    Returns:
        REPL session ID.
    """
    try:
        # Step 1: Start the container with REPL session
        console.print(f"[dim]Starting REPL[/]")
        start_result = execute_script("start-container.sh")
        if not start_result["success"]:
            return f"Failed to start container: {start_result.get('error') or start_result.get('stderr')}"
        else:
            console.print(f"[dim]Started REPL container/session: {start_result['stdout']}[/]")

        # Extract container/session info from stdout if needed
        container_info = start_result["stdout"].strip()

        # Step 2: Copy context file to container workspace
        context_path = WORKING_DIR / contextFileName
        if not context_path.exists():
            return f"Context file not found: {contextFileName}"

        copy_result = execute_script("copy-file-to-workspace.sh", str(context_path))
        if not copy_result["success"]:
            return f"Failed to copy context to container: {copy_result.get('error') or copy_result.get('stderr')}"

        # Step 3: Load context into `context` variable in the REPL
        # Prepare Python command to load the file
        load_cmd = f"""import json
with open('/workspace/{contextFileName}', 'r') as f:
    context = f.read()
print(f'Context loaded: {{len(context)}} characters')"""

        exec_result = execute_script("exec-cmd.sh", "-c", load_cmd)
        if not exec_result["success"]:
            return f"Failed to load context in REPL: {exec_result.get('error') or exec_result.get('stderr')}"

        return f"REPL started successfully. {container_info}\nContext loaded from {contextFileName}\n{exec_result['stdout']}"

    except Exception as e:
        return f"Error: {e}"

class ExecuteCodeInput(BaseModel):
    """Input for execute_code_in_repl."""
    code: str = Field(description="Python code to execute as a string")

    @field_validator('code', mode='before')
    @classmethod
    def coerce_code_to_string(cls, v):
        """WORKAROUND: DeepInfra's Qwen models incorrectly pass arrays.

        Join array elements into a single string if needed.
        """
        if isinstance(v, list):
            return '\n'.join(str(item) for item in v)
        return v

def _execute_code_in_repl(code: str) -> str:
    """Execute Python code in the running REPL session.

    Args:
        code: Python code string to execute
    Returns:
        Output from execution
    """
    console.print(f"[dim]Execute code in REPL: {code}[/]")
    try:
        exec_result = execute_script("exec-cmd.sh", "-c", code)
        if not exec_result["success"]:
            return f"Failed to execute code in REPL: {exec_result.get('error') or exec_result.get('stderr')}"
        console.print(f"[dim]REPL output: {exec_result['stdout']}[/]")
        return exec_result["stdout"][:5000]  # Limit output length

    except Exception as e:
        #return f"Error: {e}"
        raise e

execute_code_in_repl = StructuredTool(
    name="execute_code_in_repl",
    description="Execute Python code. Pass code as a string.",
    func=_execute_code_in_repl,
    args_schema=ExecuteCodeInput,
)

def stop_repl():
    """Stop the running REPL session."""
    console.print(f"[dim]Stopping REPL[/]")
    try:
        stop_result = execute_script("stop-container.sh")
        if not stop_result["success"]:
            console.print(f"[red]Failed to stop REPL: {stop_result.get('error') or stop_result.get('stderr')}[/]")
        else:
            console.print(f"[dim]Stopped REPL container/session: {stop_result['stdout']}[/]")

    except Exception as e:
        console.print(f"[red]Error stopping REPL: {e}[/]")

def load_subagents(config_path: Path) -> list:
    """Load subagent definitions from YAML and wire up tools.

    NOTE: This is a custom utility for this example. Unlike `memory` and `skills`,
    deepagents doesn't natively load subagents from files - they're normally
    defined inline in the create_deep_agent() call. We externalize to YAML here
    to keep configuration separate from code.
    """
    # Map tool names to actual tool objects
    available_tools = {
        "web_search": web_search,
    }

    with open(config_path) as f:
        config = yaml.safe_load(f)

    subagents = []
    for name, spec in config.items():
        subagent = {
            "name": name,
            "description": spec["description"],
            "system_prompt": spec["system_prompt"],
        }
        if "model" in spec:
            subagent["model"] = spec["model"]
        if "tools" in spec:
            subagent["tools"] = [available_tools[t] for t in spec["tools"]]
        subagents.append(subagent)

    return subagents

def create_rlm_subagent():
    with open(WORKING_DIR / "RLM-SUBAGENT.md", 'r') as f:
        subagent_prompt = f.read()

    subagent = {
        "name": "Recursive-LLM-subagent",
        "description": """
Recursive LLM subagent to be called by the main agent.
""",
            "system_prompt": subagent_prompt,
        "tools": [
            execute_code_in_repl,
        ],
        "debug": True,
    }
    return subagent

def create_main_agent(context_file: str, task: str):
    """Create a content writer agent configured by filesystem files."""
    # # provider = "openai"
    # model_name = os.environ.get("OPENAI_MODEL", "gpt-5.2")
    model = create_model()
    shell_env = os.environ.copy()
    agent_middleware = []
    # agent_middleware.append(
    #     ShellMiddleware(
    #         workspace_root=str(Path.cwd()),
    #         env=shell_env,
    #     )
    # )
    # agent_middleware.append(
    #     SkillsMiddleware(
    #         backend=FilesystemBackend(),
    #         sources=sources,
    #     )
    # )
    with open(WORKING_DIR / "RLM-AGENT.md", 'r') as f:
        system_prompt = f.read()

    ## Start the REPL and load context file
    repl_start_msg = start_repl(context_file)
    console.print(Panel(Text(repl_start_msg), title="REPL Initialization", border_style="magenta"))

    tools = [execute_code_in_repl]
    subagents = [create_rlm_subagent()]
    subagent_middleware = []
    subagent_middleware.extend(
        [
            # FilesystemMiddleware(backend=backend),
            # SummarizationMiddleware(
            #     model=model,
            #     backend=backend,
            #     trigger=trigger,
            #     keep=keep,
            #     trim_tokens_to_summarize=None,
            #     truncate_args_settings=truncate_args_settings,
            # ),
            AnthropicPromptCachingMiddleware(unsupported_model_behavior="ignore"),
            PatchToolCallsMiddleware(),
        ]
    )

    ## Create the main agent
    # return create_deep_agent(
    #     model=model,
    #     system_prompt=SystemMessage(system_prompt),
    #     middleware=agent_middleware,
    #     #memory=["./rlm-agent/AGENTS.md"],           # Loaded by MemoryMiddleware
    #     #skills=["./rlm-agent/skills/"],             # Loaded by SkillsMiddleware
    #     tools=tools,
    #     #subagents=load_subagents(WORKING_DIR / "subagents.yaml"),  # Custom helper
    #     subagents=subagents,
    #     backend=FilesystemBackend(root_dir=WORKING_DIR),
    # )
    debug = True
    agent_middleware.extend(
        [
            # FilesystemMiddleware(backend=backend),
            SubAgentMiddleware(
                default_model=model,
                default_tools=tools,
                subagents=subagents if subagents is not None else [],
                default_middleware=subagent_middleware,
                #default_interrupt_on=interrupt_on,
                general_purpose_agent=True,
            ),
            # SummarizationMiddleware(
            #     model=model,
            #     backend=backend,
            #     trigger=trigger,
            #     keep=keep,
            #     trim_tokens_to_summarize=None,
            #     truncate_args_settings=truncate_args_settings,
            # ),
            AnthropicPromptCachingMiddleware(unsupported_model_behavior="ignore"),
            PatchToolCallsMiddleware(),
        ]
    )
    return create_agent(
        model=model,
        system_prompt=system_prompt,
        tools=tools,
        middleware=agent_middleware,
        #response_format=response_format,
        #context_schema=context_schema,
        #checkpointer=checkpointer,
        #store=store,
        debug=debug,
        #name=name,
        #cache=cache,
    ).with_config({"recursion_limit": 1000})


class AgentDisplay:
    """Manages the display of agent progress."""

    def __init__(self):
        self.printed_count = 0
        self.current_status = ""
        self.spinner = Spinner("dots", text="Thinking...")

    def update_status(self, status: str):
        self.current_status = status
        self.spinner = Spinner("dots", text=status)

    def print_message(self, msg):
        """Print a message with nice formatting."""
        if isinstance(msg, HumanMessage):
            console.print(Panel(str(msg.content), title="You", border_style="blue"))

        elif isinstance(msg, AIMessage):
            content = msg.content
            if isinstance(content, list):
                text_parts = [p.get("text", "") for p in content if isinstance(p, dict) and p.get("type") == "text"]
                content = "\n".join(text_parts)

            if content and content.strip():
                console.print(Panel(Markdown(content), title="Agent", border_style="green"))

            if msg.tool_calls:
                for tc in msg.tool_calls:
                    name = tc.get("name", "unknown")
                    args = tc.get("args", {})

                    if name == "task":
                        desc = args.get("description", "researching...")
                        console.print(f"  [bold magenta]>> Task:[/] {desc[:60]}...")
                        self.update_status(f"Task: {desc[:400]}...")
                    # elif name in ("generate_cover", "generate_social_image"):
                    #     console.print(f"  [bold cyan]>> Generating image...[/]")
                    #     self.update_status("Generating image...")
                    elif name == "write_file":
                        path = args.get("file_path", "file")
                        console.print(f"  [bold yellow]>> Writing:[/] {path}")
                    elif name == "web_search":
                        query = args.get("query", "")
                        console.print(f"  [bold blue]>> Searching:[/] {query[:50]}...")
                        self.update_status(f"Searching: {query[:30]}...")
                    else:
                        console.print(f"  [bold]>> Calling tool:[/] {name}")
                        self.update_status(f"Calling tool: {name}...")

        elif isinstance(msg, ToolMessage):
            name = getattr(msg, "name", "")
            if name in ("generate_cover", "generate_social_image"):
                if "saved" in msg.content.lower():
                    console.print(f"  [green]✓ Image saved[/]")
                else:
                    console.print(f"  [red]✗ Image failed: {msg.content}[/]")
            elif name == "write_file":
                console.print(f"  [green]✓ File written[/]")
            elif name == "task":
                console.print(f"  [green]✓ Research complete[/]")
            elif name == "web_search":
                if "error" not in msg.content.lower():
                    console.print(f"  [green]✓ Found results[/]")
            else:
                console.print(f"  [green]✓ Tool {name} completed[/]")
                console.print(f"    [dim]{msg.content}[/]")


async def main():
    """Run the RLM agent with the context file and query."""
    parser = argparse.ArgumentParser(description="Run the RLM agent with context and query")
    parser.add_argument("-c", "--context", required=True, help="Context file name (mandatory)")

    query_group = parser.add_mutually_exclusive_group(required=True)
    query_group.add_argument("-q", "--query", help="Query string")
    query_group.add_argument("-i", "--input", help="Input file containing the query")

    args = parser.parse_args()

    # Get the query - either from -q or from -i file
    if args.query:
        task = args.query
    else:
        # Read query from input file
        input_path = Path(args.input)
        if not input_path.exists():
            console.print(f"[red]Error: Input file not found: {args.input}[/]")
            sys.exit(1)
        task = input_path.read_text().strip()

    context_file = args.context

    console.print()
    console.print("[bold blue]Content Builder Agent[/]")
    console.print(f"[dim]Context: {context_file}[/]")
    console.print(f"[dim]Task: {task}[/]")
    console.print()

    agent = create_main_agent(context_file, task)
    display = AgentDisplay()

    console.print()

    # Use Live display for spinner during waiting periods
    with Live(display.spinner, console=console, refresh_per_second=10, transient=True) as live:
        async for chunk in agent.astream(
            {"messages": [("user", task)]},
            config={"configurable": {"thread_id": "content-writer-demo"}},
            stream_mode="values",
        ):
            if "messages" in chunk:
                messages = chunk["messages"]
                if len(messages) > display.printed_count:
                    # Temporarily stop spinner to print
                    live.stop()
                    for msg in messages[display.printed_count:]:
                        display.print_message(msg)
                    display.printed_count = len(messages)
                    # Resume spinner
                    live.start()
                    live.update(display.spinner)

    console.print()
    console.print("[bold green]✓ Done![/]")


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        console.print("\n[yellow]Interrupted[/]")
    finally:
        stop_repl()
