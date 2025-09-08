#!/bin/bash

# AI-Powered HashCat Agent System - Web Interface Startup Script

# Set script directory
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$SCRIPT_DIR"

# Configuration
WEB_HOST="${WEB_HOST:-0.0.0.0}"
WEB_PORT="${WEB_PORT:-5000}"
LOG_LEVEL="${LOG_LEVEL:-INFO}"
DEBUG="${DEBUG:-false}"

# Colors for output
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
BLUE='\033[0;34m'
PURPLE='\033[0;35m'
NC='\033[0m' # No Color

# Functions
log() {
    echo -e "${GREEN}[$(date +'%Y-%m-%d %H:%M:%S')]${NC} $1"
}

error() {
    echo -e "${RED}[ERROR]${NC} $1" >&2
}

warn() {
    echo -e "${YELLOW}[WARNING]${NC} $1"
}

info() {
    echo -e "${BLUE}[INFO]${NC} $1"
}

ai_log() {
    echo -e "${PURPLE}[AI]${NC} $1"
}

# Banner
show_banner() {
    echo -e "${PURPLE}"
    cat << "EOF"
    ╔═══════════════════════════════════════════════════════════════╗
    ║               AI-Powered HashCat Agent System                 ║
    ║                     🤖 + 🔓 = 💥                           ║
    ║                                                               ║
    ║  Intelligent password cracking using LLM agents              ║
    ║  Supports: DeepSeek, OpenAI, Anthropic, Local LLMs          ║
    ╚═══════════════════════════════════════════════════════════════╝
EOF
    echo -e "${NC}"
}

# Check Python dependencies
check_dependencies() {
    log "Checking Python dependencies..."
    
    if ! command -v python3 >/dev/null 2>&1; then
        error "Python 3 is not installed"
        return 1
    fi
    
    # Check if required packages are installed
    python3 -c "
import sys
required_packages = [
    'openai', 'anthropic', 'flask', 'flask_socketio', 
    'loguru', 'pydantic', 'aiohttp'
]

missing = []
for package in required_packages:
    try:
        __import__(package.replace('-', '_'))
    except ImportError:
        missing.append(package)

if missing:
    print(f'Missing packages: {missing}')
    print('Please run: pip install -r requirements.txt')
    sys.exit(1)
else:
    print('All required packages are installed')
" || return 1
    
    return 0
}

# Check hashcat installation
check_hashcat() {
    log "Checking hashcat installation..."
    
    HASHCAT_PATH="${HASHCAT_PATH:-hashcat}"
    
    if command -v "$HASHCAT_PATH" >/dev/null 2>&1; then
        HASHCAT_VERSION=$($HASHCAT_PATH --version 2>/dev/null | head -n1)
        ai_log "Hashcat found: $HASHCAT_VERSION"
        
        # Test hashcat basic functionality
        if $HASHCAT_PATH --help >/dev/null 2>&1; then
            ai_log "Hashcat is working correctly"
            return 0
        else
            warn "Hashcat found but may have issues"
            return 0
        fi
    else
        warn "Hashcat not found at: $HASHCAT_PATH"
        warn "AI Agent will work but actual cracking will fail"
        warn "Please install hashcat or set HASHCAT_PATH environment variable"
        return 0
    fi
}

# Check environment configuration
check_environment() {
    log "Checking environment configuration..."
    
    # Load .env file if it exists
    if [ -f ".env" ]; then
        ai_log "Loading environment variables from .env file"
        export $(grep -v '^#' .env | xargs)
    else
        info "No .env file found. Using default settings."
        info "Copy .env.example to .env and configure your API keys for full functionality."
    fi
    
    # Check for API keys
    local has_api_key=false
    
    if [ -n "$DEEPSEEK_API_KEY" ]; then
        ai_log "DeepSeek API key configured"
        has_api_key=true
    fi
    
    if [ -n "$OPENAI_API_KEY" ]; then
        ai_log "OpenAI API key configured"
        has_api_key=true
    fi
    
    if [ -n "$ANTHROPIC_API_KEY" ]; then
        ai_log "Anthropic API key configured"
        has_api_key=true
    fi
    
    if [ "$has_api_key" = false ]; then
        warn "No API keys found in environment"
        warn "You'll need to configure them in the web interface"
        warn "Or set them in .env file for automatic configuration"
    fi
    
    return 0
}

# Check port availability
check_port() {
    if command -v nc >/dev/null 2>&1; then
        if nc -z "$WEB_HOST" "$WEB_PORT" 2>/dev/null; then
            error "Port $WEB_PORT is already in use"
            error "Please choose a different port or stop the service using that port"
            return 1
        else
            log "Port $WEB_PORT is available"
            return 0
        fi
    else
        warn "netcat not found, skipping port check"
        return 0
    fi
}

# Create necessary directories
setup_directories() {
    log "Setting up directories..."
    
    directories=("logs" "temp" "config")
    
    for dir in "${directories[@]}"; do
        if [ ! -d "$dir" ]; then
            mkdir -p "$dir"
            log "Created directory: $dir"
        fi
    done
}

# Start the AI web interface
start_ai_web() {
    ai_log "Starting AI-Powered HashCat Web Interface..."
    ai_log "Configuration:"
    ai_log "  - Host: $WEB_HOST"
    ai_log "  - Port: $WEB_PORT"
    ai_log "  - Debug Mode: $DEBUG"
    ai_log "  - Log Level: $LOG_LEVEL"
    echo
    log "Web interface will be available at:"
    if [ "$WEB_HOST" = "0.0.0.0" ]; then
        log "  🌐 http://localhost:$WEB_PORT"
        if command -v hostname >/dev/null 2>&1; then
            HOSTNAME=$(hostname -I 2>/dev/null | awk '{print $1}' || echo "your-ip")
            log "  🌐 http://$HOSTNAME:$WEB_PORT (network access)"
        fi
    else
        log "  🌐 http://$WEB_HOST:$WEB_PORT"
    fi
    echo
    ai_log "🚀 Ready to crack passwords with AI assistance!"
    ai_log "📚 Configure your LLM provider in the web interface to get started"
    echo
    
    export PYTHONPATH="$SCRIPT_DIR:$PYTHONPATH"
    
    # Convert debug string to flag
    DEBUG_FLAG=""
    if [ "$DEBUG" = "true" ] || [ "$DEBUG" = "True" ] || [ "$DEBUG" = "1" ]; then
        DEBUG_FLAG="--debug"
    fi
    
    python3 -m src.web.ai_app \
        --host "$WEB_HOST" \
        --port "$WEB_PORT" \
        --log-level "$LOG_LEVEL" \
        $DEBUG_FLAG
}

# Main execution
main() {
    show_banner
    
    log "AI HashCat Agent System - Web Interface"
    log "======================================"
    
    # Setup
    setup_directories
    
    # Check dependencies
    if ! check_dependencies; then
        exit 1
    fi
    
    # Check hashcat
    check_hashcat
    
    # Check environment
    check_environment
    
    # Check port availability
    if ! check_port; then
        exit 1
    fi
    
    # Start the AI web interface
    start_ai_web
}

# Handle signals
cleanup() {
    echo
    ai_log "Shutting down AI Web Interface..."
    ai_log "Thanks for using AI-Powered HashCat! 🤖"
    exit 0
}

trap cleanup SIGINT SIGTERM

# Parse command line arguments
while [[ $# -gt 0 ]]; do
    case $1 in
        --host)
            WEB_HOST="$2"
            shift 2
            ;;
        --port)
            WEB_PORT="$2"
            shift 2
            ;;
        --debug)
            DEBUG="true"
            shift
            ;;
        --log-level)
            LOG_LEVEL="$2"
            shift 2
            ;;
        -h|--help)
            echo "Usage: $0 [OPTIONS]"
            echo ""
            echo "AI-Powered HashCat Agent System Web Interface"
            echo ""
            echo "Options:"
            echo "  --host HOST         Web server host (default: 0.0.0.0)"
            echo "  --port PORT         Web server port (default: 5000)"
            echo "  --debug             Enable debug mode"
            echo "  --log-level LEVEL   Log level (default: INFO)"
            echo "  -h, --help         Show this help message"
            echo ""
            echo "Environment Variables:"
            echo "  DEEPSEEK_API_KEY    DeepSeek API key"
            echo "  OPENAI_API_KEY      OpenAI API key"
            echo "  ANTHROPIC_API_KEY   Anthropic API key"
            echo "  HASHCAT_PATH        Path to hashcat binary"
            echo ""
            echo "Example:"
            echo "  $0 --host 127.0.0.1 --port 8080 --debug"
            echo ""
            exit 0
            ;;
        *)
            error "Unknown option: $1"
            echo "Use --help for usage information"
            exit 1
            ;;
    esac
done

# Run main function
main "$@"