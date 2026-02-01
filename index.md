---
title: "Building a reMarkable PDF Splitter for LLM-Friendly Handwritten Notes"
date: 2025-01-31
tags: [remarkable, pdf, llm, vision, automation, docker]
---

# Building a reMarkable PDF Splitter for LLM-Friendly Handwritten Notes

## The Problem: 60-Inch PDFs Don't Play Nice with AI

I love my reMarkable tablet. There's something satisfying about writing notes by hand that typing just can't replicate. The friction of pen on paper (or e-ink) forces me to think more carefully about what I'm writing, and studies suggest handwriting improves retention.

But there's a catch.

When I export my handwritten notes through [Scrybble](https://scrybble.ink/) to sync them to my Obsidian vault, they arrive as single, impossibly tall PDF pages. A typical meeting notes document might be 60+ inches long—a continuous scroll of handwriting that works fine on the reMarkable itself but becomes unwieldy everywhere else.

This created three problems:

1. **PDF viewers hate it.** Try scrolling through a 5000-pixel tall page in Preview or Adobe Reader. The zoom is wrong, navigation is painful, and printing is a disaster.

2. **Search and organization suffer.** A single giant page means no logical breaks, no way to reference "page 3" in a discussion, no table of contents.

3. **LLMs can't process it effectively.** This was the real kicker for my workflow.

## Why Vision LLMs Struggle with Tall Pages

I've been experimenting with using Vision-capable LLMs (GPT-4V, Claude's vision, etc.) to analyze my handwritten notes. The use cases are compelling:

- **Extracting action items** from meeting notes
- **Summarizing** lengthy brainstorming sessions
- **Converting** handwritten diagrams to structured formats
- **Searching** across handwritten content that OCR struggles with

But when I fed these LLMs my reMarkable exports, the results were disappointing. The models would:

- Miss content near the bottom of very tall images
- Lose context when the "page" exceeded their processing window
- Produce inconsistent results depending on how the image was scaled
- Sometimes fail entirely with errors about image dimensions

The issue is that Vision LLMs are optimized for reasonably-sized images—photos, documents, screenshots. A 400x5000 pixel image of handwritten text pushes against their architectural assumptions.

## The Solution: Intelligent Whitespace Splitting

The fix seems obvious in retrospect: split the tall PDFs into normal pages. But where?

I could split at fixed intervals (every 700 pixels), but that would cut through sentences, diagrams, and thoughts mid-stroke. The results would be jarring and potentially lose context.

Instead, I built a splitter that **finds natural break points**—the horizontal whitespace bands between paragraphs, sections, and thoughts. Here's how it works:

### 1. Render to Image

First, we render each PDF page to a grayscale image using `pdftoppm`. This gives us a pixel-level view of the content.

### 2. Analyze Row Brightness

We calculate the mean brightness of each horizontal row of pixels. Rows that are mostly white paper (brightness > 248 on a 0-255 scale) are potential split candidates.

### 3. Find Whitespace Gaps

We scan for continuous bands of white rows. A gap needs to be at least 25 pixels tall to qualify—enough to indicate a real break between content, not just line spacing.

### 4. Select Optimal Splits

Here's where it gets interesting. We don't just split at every whitespace gap. Instead, we:

- Target approximately 700 pixels per output page (configurable)
- Prefer larger gaps when multiple options exist nearby
- Look ahead to avoid creating awkwardly short final pages

The algorithm is greedy but considers local context, producing pages that feel naturally divided.

### 5. Reassemble as PDF

Finally, we create new PDF pages by cropping the original at the selected split points, preserving vector quality where possible.

## Making It Production-Ready

A proof-of-concept is one thing. Running this reliably on a home server is another. The tool evolved to handle real-world requirements:

### Continuous Watching

The splitter runs as a Docker container, watching the Scrybble export directory for new files. When a new PDF appears, it's automatically processed and the split version appears in my Obsidian vault within seconds.

### Skip Detection via Metadata

Early versions had an annoying problem: if the input and output directories overlapped, or if I restarted the container, it would re-process everything.

The fix was elegant—we embed a custom metadata marker (`/RemarkableSplitter: processed`) in every output PDF. On startup, the splitter checks for this marker and skips files it's already handled. This survives file moves, copies, and system restarts.

### Compression for Manageable File Sizes

Splitting a tall PDF into 40 pages can balloon file size due to PDF overhead. We added optional Ghostscript compression with presets tuned for different use cases:

| Preset | DPI | Best For |
|--------|-----|----------|
| `none` | Original | Maximum quality |
| `light` | 200 | **Default** - OCR/Vision compatible |
| `medium` | 150 | Balance of size and quality |
| `aggressive` | 100 | Smallest files |

The `light` preset (200 DPI) reduces file size significantly while preserving enough detail for Vision LLMs to accurately read handwriting.

### Failure Recovery

Large PDFs with many pages can exhaust memory or timeout. Rather than crash-looping forever, the splitter tracks failures and backs off—retrying after 5 minutes, then giving up after 3 attempts. Problematic files don't block the processing of new arrivals.

## The LLM Workflow Now

With the splitter in place, my workflow looks like this:

1. **Write** notes on reMarkable during meetings, brainstorms, reading sessions
2. **Sync** automatically via Scrybble to my server
3. **Split** automatically via this tool into readable pages
4. **Compress** to OCR-friendly file sizes
5. **Analyze** with Vision LLMs as needed

When I ask Claude to "extract action items from today's meeting notes," it now receives 4-5 reasonably-sized pages instead of one impossible scroll. The results are dramatically better—more complete, more accurate, and more useful.

## Technical Details

The tool is built with:

- **Python** for the core logic
- **pypdf** for PDF manipulation
- **Pillow + NumPy** for image analysis
- **Ghostscript** for compression
- **Watchdog** for filesystem monitoring
- **Docker** for deployment

It's designed to run alongside Scrybble (or any reMarkable sync tool) and integrates cleanly with note-taking systems like Obsidian.

## Try It Yourself

The project is open source and available on GitHub:

**[github.com/delize/remarkable-pdf-splitter](https://github.com/delize/remarkable-pdf-splitter)**

Quick start:

```bash
git clone https://github.com/delize/remarkable-pdf-splitter.git
cd remarkable-pdf-splitter

# Configure your paths
echo "INPUT_DIR=/path/to/scrybble/exports" > .env
echo "OUTPUT_DIR=/path/to/obsidian/vault" >> .env
echo "UID=$(id -u)" >> .env
echo "GID=$(id -g)" >> .env

# Run
docker compose up -d
```

The defaults work well for most reMarkable exports, but everything is configurable—page height targets, whitespace sensitivity, compression levels, and more.

## Conclusion

The reMarkable is a fantastic device for capturing thoughts in a natural, distraction-free way. But getting those thoughts *out* and into modern AI-powered workflows required bridging a gap. This splitter is that bridge—turning unwieldy scroll-documents into structured, LLM-friendly pages without losing the organic flow of handwritten notes.

If you're using a reMarkable and experimenting with Vision LLMs, give it a try. Your AI assistant will thank you.

---

*Built with frustration, solved with Python, deployed with Docker.*
