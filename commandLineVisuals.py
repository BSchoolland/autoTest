#!/usr/bin/env python3
"""
Command Line Visuals Module
Provides colored, formatted output functions for the autoTest CLI.
"""

import time
import sys
from typing import Optional

# ANSI Color Codes
class Colors:
    # Basic colors
    BLACK = '\033[30m'
    RED = '\033[31m'
    GREEN = '\033[32m'
    YELLOW = '\033[33m'
    BLUE = '\033[34m'
    MAGENTA = '\033[35m'
    CYAN = '\033[36m'
    WHITE = '\033[37m'

    # Bright colors
    BRIGHT_BLACK = '\033[90m'
    BRIGHT_RED = '\033[91m'
    BRIGHT_GREEN = '\033[92m'
    BRIGHT_YELLOW = '\033[93m'
    BRIGHT_BLUE = '\033[94m'
    BRIGHT_MAGENTA = '\033[95m'
    BRIGHT_CYAN = '\033[96m'
    BRIGHT_WHITE = '\033[97m'

    # Styles
    RESET = '\033[0m'
    BOLD = '\033[1m'
    DIM = '\033[2m'
    UNDERLINE = '\033[4m'
    BLINK = '\033[5m'
    REVERSE = '\033[7m'
    STRIKETHROUGH = '\033[9m'

    # Background colors
    BG_BLACK = '\033[40m'
    BG_RED = '\033[41m'
    BG_GREEN = '\033[42m'
    BG_YELLOW = '\033[43m'
    BG_BLUE = '\033[44m'
    BG_MAGENTA = '\033[45m'
    BG_CYAN = '\033[46m'
    BG_WHITE = '\033[47m'


class CLI:
    """Main CLI visual functions"""

    @staticmethod
    def print_header(title: str, width: int = 60) -> None:
        """Print a formatted header with borders"""
        print(f"\n{Colors.BRIGHT_CYAN}{'=' * width}{Colors.RESET}")
        print(f"{Colors.BRIGHT_CYAN}║{Colors.RESET} {Colors.BOLD}{title.center(width - 4)}{Colors.RESET} {Colors.BRIGHT_CYAN}║{Colors.RESET}")
        print(f"{Colors.BRIGHT_CYAN}{'=' * width}{Colors.RESET}\n")

    @staticmethod
    def print_status(message: str, status_type: str = "info", end: str = "\n") -> None:
        """Print colored status messages"""
        timestamp = time.strftime("%H:%M:%S")

        if status_type == "success":
            icon = "✓"
            color = Colors.BRIGHT_GREEN
        elif status_type == "error":
            icon = "✗"
            color = Colors.BRIGHT_RED
        elif status_type == "warning":
            icon = "⚠"
            color = Colors.BRIGHT_YELLOW
        elif status_type == "info":
            icon = "ℹ"
            color = Colors.BRIGHT_BLUE
        else:
            icon = "•"
            color = Colors.BRIGHT_WHITE

        print(f"{Colors.DIM}[{timestamp}]{Colors.RESET} {color}{icon} {message}{Colors.RESET}", end=end)

    @staticmethod
    def print_success(message: str) -> None:
        """Print a success message"""
        CLI.print_status(message, "success")

    @staticmethod
    def print_error(message: str) -> None:
        """Print an error message"""
        CLI.print_status(message, "error")

    @staticmethod
    def print_warning(message: str) -> None:
        """Print a warning message"""
        CLI.print_status(message, "warning")

    @staticmethod
    def print_info(message: str, end: str = "\n") -> None:
        """Print an info message"""
        CLI.print_status(message, "info", end=end)

    @staticmethod
    def print_progress(current: int, total: int, message: str = "Progress") -> None:
        """Print a progress indicator"""
        percentage = (current / total) * 100 if total > 0 else 0
        bar_length = 30
        filled_length = int(bar_length * current // total) if total > 0 else 0

        bar = "█" * filled_length + "░" * (bar_length - filled_length)

        print(f"\r{Colors.BRIGHT_BLUE}ℹ {message}: {Colors.RESET}[{bar}] {percentage:5.1f}", end="", flush=True)

        if current >= total:
            print()  # New line when complete

    @staticmethod
    def print_ai_thinking(message: str = "AI is analyzing...") -> None:
        """Print AI processing indicator"""
        print(f"{Colors.BRIGHT_MAGENTA}🤖 {message}{Colors.RESET}")
        print(f"{Colors.DIM}   Please wait while the AI processes the image...{Colors.RESET}")

    @staticmethod
    def print_ai_result(answer_type: str, content: str) -> None:
        """Print AI analysis results"""
        if answer_type == "singleAnswer":
            print(f"{Colors.BRIGHT_GREEN}📝 Single Answer: {Colors.RESET}{Colors.BOLD}{content}{Colors.RESET}")
        elif answer_type == "putInOrder":
            print(f"{Colors.BRIGHT_CYAN}🔢 Ordered Answers: {Colors.RESET}{Colors.BOLD}{content}{Colors.RESET}")
        else:
            print(f"{Colors.BRIGHT_YELLOW}❓ Cannot Answer: {Colors.RESET}{content}")

    @staticmethod
    def print_action(message: str) -> None:
        """Print an action being performed"""
        print(f"{Colors.BRIGHT_YELLOW}⚡ {message}{Colors.RESET}")

    @staticmethod
    def print_separator(char: str = "─", length: int = 60) -> None:
        """Print a separator line"""
        print(f"{Colors.DIM}{char * length}{Colors.RESET}")

    @staticmethod
    def print_boxed_message(message: str, width: int = 60) -> None:
        """Print a message in a box"""
        lines = message.split('\n')
        max_line_length = max(len(line) for line in lines) if lines else 0
        actual_width = max(width, max_line_length + 4)

        print(f"{Colors.BRIGHT_CYAN}┌{'─' * (actual_width - 2)}┐{Colors.RESET}")
        for line in lines:
            padding = actual_width - len(line) - 2
            print(f"{Colors.BRIGHT_CYAN}│{Colors.RESET} {line}{' ' * padding}{Colors.BRIGHT_CYAN} │{Colors.RESET}")
        print(f"{Colors.BRIGHT_CYAN}└{'─' * (actual_width - 2)}┘{Colors.RESET}")

    @staticmethod
    def clear_screen() -> None:
        """Clear the terminal screen"""
        os.system('clear' if os.name == 'posix' else 'cls')

    @staticmethod
    def print_startup_banner() -> None:
        """Print the startup banner"""
        banner = """
 █████╗ ██╗   ██╗████████╗ ██████╗     ████████╗███████╗███████╗████████╗
██╔══██╗██║   ██║╚══██╔══╝██╔═══██╗    ╚══██╔══╝██╔════╝██╔════╝╚══██╔══╝
███████║██║   ██║   ██║   ██║   ██║       ██║   █████╗  ███████╗   ██║   
██╔══██║██║   ██║   ██║   ██║   ██║       ██║   ██╔══╝  ╚════██║   ██║   
██║  ██║╚██████╔╝   ██║   ╚██████╔╝       ██║   ███████╗███████║   ██║   
╚═╝  ╚═╝ ╚═════╝    ╚═╝    ╚═════╝        ╚═╝   ╚══════╝╚══════╝   ╚═╝   
                              
        """
        print(f"{Colors.BRIGHT_CYAN}{banner}{Colors.RESET}")
        CLI.print_header("AI-Powered Test Automation System", 70)
        print(f"{Colors.BRIGHT_GREEN}✓ System initialized successfully{Colors.RESET}")
        print(f"{Colors.BRIGHT_BLUE}ℹ Ready to analyze questions and provide answers{Colors.RESET}")
        print()


# Progress Spinner Class
class ProgressSpinner:
    def __init__(self, message: str = "Processing"):
        self.message = message
        self.frames = ["⠋", "⠙", "⠹", "⠸", "⠼", "⠴", "⠦", "⠧", "⠇", "⠏"]
        self.current_frame = 0
        self.running = False

    def __enter__(self):
        self.start()
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        self.stop()

    def start(self) -> None:
        """Start the spinner animation"""
        self.running = True
        import threading
        self.thread = threading.Thread(target=self._animate, daemon=True)
        self.thread.start()

    def stop(self) -> None:
        """Stop the spinner animation"""
        self.running = False
        if hasattr(self, 'thread'):
            self.thread.join()
        print("\r" + " " * (len(self.message) + 10) + "\r", end="")

    def _animate(self) -> None:
        """Animation loop"""
        while self.running:
            frame = self.frames[self.current_frame]
            print(f"\r{Colors.BRIGHT_CYAN}{frame} {self.message}...{Colors.RESET}", end="", flush=True)
            self.current_frame = (self.current_frame + 1) % len(self.frames)
            time.sleep(0.1)


def print_colored_text(text: str, color: str, bold: bool = False, end: str = "\n") -> None:
    """Print text with specified color and optional bold formatting"""
    color_code = Colors.BOLD + color if bold else color
    print(f"{color_code}{text}{Colors.RESET}", end=end)


def format_duration(seconds: float) -> str:
    """Format seconds into a human-readable duration"""
    if seconds < 60:
        return f"{seconds:.1f}s"
    elif seconds < 3600:
        minutes = int(seconds // 60)
        secs = seconds % 60
        return f"{minutes}m {secs:.1f}s"
    else:
        hours = int(seconds // 3600)
        minutes = int((seconds % 3600) // 60)
        return f"{hours}h {minutes}m"
