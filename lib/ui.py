"""UI-Hilfsfunktionen fuer die Terminal-Ausgabe (mit optionalem Rich-Support)."""

try:
    from rich.console import Console
    from rich.panel import Panel
    from rich.prompt import Prompt, Confirm
    from rich.table import Table
    from rich import print as rprint
    console = Console()
    RICH = True
except ImportError:
    RICH = False
    console = None


def header(text):
    if RICH:
        console.print(Panel(text, style="bold blue"))
    else:
        print(f"\n{'=' * 60}\n  {text}\n{'=' * 60}")


def info(text):
    if RICH:
        console.print(f"[cyan]{text}[/cyan]")
    else:
        print(f"  {text}")


def success(text):
    if RICH:
        console.print(f"[bold green]{text}[/bold green]")
    else:
        print(f"  [OK] {text}")


def warn(text):
    if RICH:
        console.print(f"[bold yellow]{text}[/bold yellow]")
    else:
        print(f"  [!] {text}")


def error(text):
    if RICH:
        console.print(f"[bold red]{text}[/bold red]")
    else:
        print(f"  [FEHLER] {text}")


def ask(prompt_text, default=''):
    if RICH:
        return Prompt.ask(prompt_text, default=default)
    if default:
        val = input(f"  {prompt_text} [{default}]: ").strip()
        return val if val else default
    return input(f"  {prompt_text}: ").strip()


def ask_yes_no(prompt_text, default=True):
    if RICH:
        return Confirm.ask(prompt_text, default=default)
    d = 'J/n' if default else 'j/N'
    val = input(f"  {prompt_text} [{d}]: ").strip().lower()
    if not val:
        return default
    return val in ('j', 'ja', 'y', 'yes')


def ask_choice(prompt_text, choices):
    print()
    for i, (key, label) in enumerate(choices, 1):
        if RICH:
            console.print(f"  [bold]{i}[/bold]. {label}")
        else:
            print(f"  {i}. {label}")
    while True:
        try:
            val = input(f"\n  {prompt_text} [1-{len(choices)}]: ").strip()
            idx = int(val) - 1
            if 0 <= idx < len(choices):
                return choices[idx][0]
        except (ValueError, IndexError):
            pass
        print(f"  Bitte eine Zahl zwischen 1 und {len(choices)} eingeben.")


def ask_multiline(prompt_text):
    print(f"\n  {prompt_text}")
    print("  (Beende mit einer leeren Zeile)")
    lines = []
    while True:
        line = input("  > ")
        if not line.strip():
            break
        lines.append(line)
    return '\n'.join(lines)


def show_text(text, title="Text"):
    """Zeigt den vollstaendigen Text an."""
    if RICH:
        console.print(Panel(text, title=title, border_style="dim"))
    else:
        print(f"\n  --- {title} ---")
        print(f"  {text}")
        print(f"  --- Ende ---")
