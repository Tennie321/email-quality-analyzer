#!/usr/bin/env python3
"""
Agency Email Deliverability & Copy Quality Analyzer v1.0
──────────────────────────────────────────────────────────
Analyzes cold email copy for:
  • Spam trigger detection
  • Readability scoring (Flesch-Kincaid)
  • Subject line effectiveness
  • Deliverability risk assessment
  • Sentiment & tone analysis
  • Improvement suggestions

Complementary product to Cold Email Swipe File PRO ($19).
Part of the AI Revenue Toolkit bundle ($37).
"""

import math
import json
import re
import sys
import csv
import os
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Optional, Tuple

# ── Spam trigger words (grouped by category) ──
SPAM_TRIGGERS: Dict[str, List[str]] = {
    "monetary": [
        "free", "money", "cash", "earn", "income", "profit", "discount",
        "save", "bargain", "cheap", "price", "cost", "budget", "affordable",
        "no investment required", "millions", "million dollars", "extra cash",
        "make money", "double your", "$$$", "100% free",
    ],
    "urgency": [
        "limited time", "act now", "don't miss", "hurry", "expires",
        "deadline", "last chance", "offer expires", "while stocks last",
        "only today", "immediate action", "urgent", "limited supply",
        "act today", "ends soon", "now only",
    ],
    "overpromise": [
        "guaranteed", "results", "instant", "miracle", "secret",
        "hidden", "exclusive", "never before", "amazing",
        "unbelievable", "incredible", "life-changing", "breakthrough",
        "revolutionary", "proven", "cure", "eliminate", "stop",
        "guarantee", "risk-free", "no obligation",
    ],
    "spammy_format": [
        "!!!", "???", "click here", "subscribe now", "order now",
        "buy now", "call now", "visit our website", "www.", "http://",
        "click below", "open rates", "unsubscribe", "all caps",
        "100%", "congratulations", "winner", "prize", "awarded",
        "#1", "top 10", "#1 ranked",
    ],
    "deceptive": [
        "not spam", "this is not spam", "legitimate business",
        "unsolicited", "one-time", "specially selected",
        "you've been chosen", "you have been selected",
        "exclusive offer just for", "dear friend", "dear sir",
    ],
}

# ── Readability helpers ──
def _count_syllables(word: str) -> int:
    """Estimate syllable count in a word (simple heuristic)."""
    word = word.lower().strip().rstrip(".,!?:;\"'")
    if not word:
        return 0
    vowels = "aeiouy"
    count = 0
    prev_vowel = False
    for ch in word:
        is_v = ch in vowels
        if is_v and not prev_vowel:
            count += 1
        prev_vowel = is_v
    if word.endswith("e") and count > 1:
        count -= 1
    if word.endswith("le") and len(word) > 2 and word[-3] not in vowels:
        count += 1
    return max(1, count)


def flesch_reading_ease(text: str) -> float:
    """Calculate Flesch Reading Ease score (0-100). Higher = easier."""
    sentences = re.findall(r'[^.!?]+[.!?]', text) or [text]
    words = text.split()
    if not words:
        return 0.0
    total_syllables = sum(_count_syllables(w) for w in words)
    n_words = len(words)
    n_sentences = max(1, len(sentences))
    return 206.835 - 1.015 * (n_words / n_sentences) - 84.6 * (total_syllables / n_words)


def flesch_kincaid_grade(text: str) -> float:
    """Calculate Flesch-Kincaid Grade Level."""
    sentences = re.findall(r'[^.!?]+[.!?]', text) or [text]
    words = text.split()
    if not words:
        return 0.0
    total_syllables = sum(_count_syllables(w) for w in words)
    n_words = len(words)
    n_sentences = max(1, len(sentences))
    return 0.39 * (n_words / n_sentences) + 11.8 * (total_syllables / n_words) - 15.59


# ── Core analysis ──
def analyze_spam_triggers(text: str) -> Dict:
    """Find spam trigger words and categorize them."""
    lower = text.lower()
    found_categories: Dict[str, List[str]] = {}
    total_matches = 0
    all_matches = set()

    for category, triggers in SPAM_TRIGGERS.items():
        matches = []
        for t in triggers:
            if t in lower:
                matches.append(t)
                all_matches.add(t)
        if matches:
            found_categories[category] = matches
            total_matches += len(matches)

    # Check for all-caps words (3+ characters)
    all_caps = re.findall(r'\b[A-Z]{3,}\b', text)
    if all_caps:
        found_categories.setdefault("all_caps_warning", all_caps)
        total_matches += len(all_caps)

    # Score: 0 triggers = 100, each trigger reduces score
    penalty = min(total_matches * 8, 80)
    score = max(0, 100 - penalty)

    risk = "low"
    if total_matches >= 8:
        risk = "high"
    elif total_matches >= 4:
        risk = "medium"

    return {
        "total_triggers": total_matches,
        "by_category": found_categories,
        "all_matches": list(all_matches),
        "score": score,
        "risk_level": risk,
    }


def analyze_subject_line(subject: str) -> Dict:
    """Evaluate subject line effectiveness."""
    if not subject:
        return {"error": "No subject line provided", "score": 0}

    score = 50  # Start at 50
    suggestions = []

    # Length check
    n = len(subject)
    if 30 <= n <= 55:
        score += 20
    elif 20 <= n <= 65:
        score += 10
    elif n < 10:
        score -= 20
        suggestions.append("Subject too short (<10 chars). Add more context.")
    elif n > 80:
        score -= 15
        suggestions.append("Subject too long (>80 chars). May be truncated in inbox.")

    # Personalization
    has_personalization = any(p in subject.lower() for p in
                              ["{", "{{", "name", "company", "[", "|"])
    if has_personalization:
        score += 15
    else:
        suggestions.append("Add personalization tokens ({name}, {company}) to boost open rates.")

    # Question format
    if subject.strip().endswith("?"):
        score += 10

    # Spammy subject patterns
    spammy_patterns = ["free", "!!!", "???", "act now", "limited", "don't miss",
                       "guaranteed", "click here", "buy now"]
    for pat in spammy_patterns:
        if pat.lower() in subject.lower():
            score -= 10
            suggestions.append(f"Remove spammy subject pattern: '{pat}'.")

    # Capitalization
    if subject.isupper():
        score -= 20
        suggestions.append("Subject is ALL CAPS, which triggers spam filters.")
    elif subject[0].islower():
        score -= 5
        suggestions.append("Capitalize first letter of subject line for professionalism.")

    return {
        "subject": subject,
        "length": n,
        "score": max(0, min(100, score)),
        "has_personalization": has_personalization,
        "suggestions": suggestions,
    }


def analyze_readability(text: str) -> Dict:
    """Analyze readability and suggest improvements."""
    if not text.strip():
        return {"error": "No text provided", "score": 0}

    fre = flesch_reading_ease(text)
    fkg = flesch_kincaid_grade(text)
    words = text.split()
    sentences = re.findall(r'[^.!?]+[.!?]', text) or [text]
    avg_words_per_sentence = len(words) / max(1, len(sentences))
    long_words = [w for w in words if len(w.rstrip(".,!?:;\"'")) > 8]

    # Score: Flesch of 60-70 is ideal for business
    if fre >= 90:
        score = 80
        level = "Very Easy"
    elif fre >= 80:
        score = 85
        level = "Easy"
    elif fre >= 70:
        score = 90
        level = "Fairly Easy"
    elif fre >= 60:
        score = 95  # Sweet spot for cold email
        level = "Standard"
    elif fre >= 50:
        score = 80
        level = "Fairly Difficult"
    elif fre >= 30:
        score = 60
        level = "Difficult"
    else:
        score = 40
        level = "Very Confusing"

    suggestions = []
    if avg_words_per_sentence > 25:
        suggestions.append(f"Sentences average {avg_words_per_sentence:.0f} words. Keep under 20 for cold emails.")
    if len(long_words) > len(words) * 0.15:
        pct = 100 * len(long_words) / len(words)
        suggestions.append(f"Long words make up {pct:.0f}% of copy. Simplify vocabulary.")
    if fre < 50:
        suggestions.append("Text is too complex. Aim for Grade 8-10 reading level (Flesch 60-70).")

    return {
        "flesch_reading_ease": round(fre, 1),
        "flesch_kincaid_grade": round(fkg, 1),
        "level": level,
        "score": max(0, min(100, score)),
        "avg_words_per_sentence": round(avg_words_per_sentence, 1),
        "long_word_pct": round(100 * len(long_words) / max(1, len(words)), 1),
        "suggestions": suggestions,
    }


def analyze_sentiment(text: str) -> Dict:
    """Basic positive/negative word sentiment."""
    positive = [
        "help", "improve", "grow", "save", "increase", "streamline",
        "optimize", "succeed", "better", "faster", "efficient",
        "value", "opportunity", "solution", "benefit", "results",
        "work", "proven", "expert", "trusted", "partner",
        "scale", "automate", "simplify", "innovative",
    ]
    negative = [
        "problem", "issue", "struggle", "fail", "pain", "costly",
        "expensive", "difficult", "hard", "stress", "waste",
        "complicated", "broken", "slow", "outdated", "bad",
        "terrible", "frustrating", "annoying", "threaten",
    ]

    lower = text.lower()
    pos_hits = sum(1 for w in positive if re.search(rf'\b{w}\b', lower))
    neg_hits = sum(1 for w in negative if re.search(rf'\b{w}\b', lower))
    total = pos_hits + neg_hits or 1

    return {
        "positive_words": pos_hits,
        "negative_words": neg_hits,
        "ratio": round(pos_hits / total, 2),
        "tone": "positive" if pos_hits > neg_hits else "neutral" if pos_hits == neg_hits else "negative",
    }


def analyze_structure(text: str) -> Dict:
    """Analyze email structure and formatting."""
    lines = [l.strip() for l in text.split("\n") if l.strip()]
    score = 50
    suggestions = []

    # Check for greeting
    has_greeting = any(re.match(r'^(hi|hey|hello|dear|good\s+(morning|afternoon|evening))', l, re.I) for l in lines[:3])
    if has_greeting:
        score += 15
    else:
        suggestions.append("Missing greeting. Even cold emails need 'Hi {name},'.")

    # Check for sign-off
    has_signoff = any(re.match(r'^(thanks|thank\s+you|best|regards|cheers|sincerely|looking\s+forward)', l, re.I) for l in lines[-3:])
    if has_signoff:
        score += 15
    else:
        suggestions.append("Missing sign-off. Add 'Best regards,' or equivalent.")

    # Paragraph length
    paragraphs = [p for p in text.split("\n\n") if p.strip()]
    long_paras = [p for p in paragraphs if len(p.split()) > 100]
    if long_paras:
        score -= 10
        suggestions.append(f"{len(long_paras)} paragraph(s) are over 100 words. Break them up.")

    # Line length
    very_long_lines = sum(1 for l in lines if len(l) > 120)
    if very_long_lines:
        score -= 5
        suggestions.append(f"{very_long_lines} line(s) exceed 120 chars. Keep lines under 80 chars.")

    # Personalization tokens
    has_tokens = bool(re.search(r'\{[^}]+\}', text))
    if has_tokens:
        score += 10
    else:
        suggestions.append("No personalization tokens ({name}, {company}). Add at least one.")

    # Call to action
    cta_phrases = ["book", "call", "schedule", "meet", "chat", "free consultation",
                   "sign up", "let's talk", "reply", "15 minutes", "quick call"]
    has_cta = any(p in text.lower() for p in cta_phrases)
    if has_cta:
        score += 15
    else:
        suggestions.append("No clear call-to-action. Tell them what to do next.")

    # Length optimization
    word_count = len(text.split())
    if 50 <= word_count <= 150:
        score += 10
    elif word_count < 50:
        score -= 5
        suggestions.append("Email too short (<50 words). Add more value before CTA.")
    elif word_count > 300:
        score -= 10
        suggestions.append(f"Email is {word_count} words — too long for cold outreach. Cut to 80-150 words.")

    return {
        "has_greeting": has_greeting,
        "has_signoff": has_signoff,
        "has_cta": has_cta,
        "has_personalization_tokens": has_tokens,
        "word_count": len(text.split()),
        "paragraph_count": max(1, len([p for p in text.split("\n\n") if p.strip()])),
        "score": max(0, min(100, score)),
        "suggestions": suggestions,
    }


def full_analysis(subject: str = "", body: str = "") -> Dict:
    """Run all analyses and compile a report."""
    full_text = f"{subject}\n\n{body}" if subject else body

    spam = analyze_spam_triggers(full_text)
    subject_analysis = analyze_subject_line(subject)
    readability = analyze_readability(body if body else full_text)
    sentiment = analyze_sentiment(full_text)
    structure = analyze_structure(body if body else full_text)

    # Overall score (weighted)
    weights = {"spam": 0.25, "subject": 0.20, "readability": 0.20, "structure": 0.25, "sentiment": 0.10}
    overall = (
        spam["score"] * weights["spam"] +
        subject_analysis["score"] * weights["subject"] +
        readability["score"] * weights["readability"] +
        structure["score"] * weights["structure"] +
        (100 if sentiment["tone"] != "negative" else 50) * weights["sentiment"]
    )

    # Collect all suggestions
    all_suggestions = []
    all_suggestions.extend(structure.get("suggestions", []))
    all_suggestions.extend(readability.get("suggestions", []))
    all_suggestions.extend(subject_analysis.get("suggestions", []))
    if spam["risk_level"] != "low":
        all_suggestions.append(f"⚠ High spam risk ({spam['total_triggers']} triggers). Remove trigger words.")
    all_suggestions = all_suggestions[:12]  # Top 12

    grade = "A"
    if overall < 90:
        grade = "B"
    if overall < 80:
        grade = "C"
    if overall < 65:
        grade = "D"
    if overall < 50:
        grade = "F"

    return {
        "report_metadata": {
            "tool": "Agency Email Deliverability & Copy Quality Analyzer v1.0",
            "analyzed_at": datetime.now().isoformat(),
            "email_length_chars": len(full_text),
            "email_length_words": len(full_text.split()),
        },
        "overall": {
            "score": round(overall, 1),
            "grade": grade,
            "deliverability_estimate": "Excellent" if overall >= 85 else "Good" if overall >= 70 else "Fair" if overall >= 55 else "Poor",
            "send_confidence": "✅ Send with confidence" if overall >= 80 else "⚠ Needs improvement" if overall >= 60 else "❌ Do not send — rewrite",
            "top_suggestions": all_suggestions[:5],
        },
        "spam_analysis": spam,
        "subject_analysis": subject_analysis,
        "readability_analysis": readability,
        "sentiment_analysis": sentiment,
        "structure_analysis": structure,
    }


def print_report(report: Dict, format: str = "pretty") -> str:
    """Render the report as formatted text or JSON."""
    if format == "json":
        return json.dumps(report, indent=2)

    o = report["overall"]
    meta = report["report_metadata"]
    spam = report["spam_analysis"]
    subj_a = report["subject_analysis"]
    read_a = report["readability_analysis"]
    sent_a = report["sentiment_analysis"]
    struct_a = report["structure_analysis"]

    lines = []
    lines.append("=" * 68)
    lines.append(f"  AGENCY EMAIL DELIVERABILITY & COPY QUALITY ANALYZER")
    lines.append(f"  {meta['analyzed_at']}")
    lines.append(f"  {meta['email_length_words']} words · {meta['email_length_chars']} chars")
    lines.append("=" * 68)

    lines.append(f"\n  📊 OVERALL SCORE: {o['score']}/100  [Grade: {o['grade']}]")
    lines.append(f"  Deliverability: {o['deliverability_estimate']}")
    lines.append(f"  Verdict: {o['send_confidence']}")

    if o["top_suggestions"]:
        lines.append(f"\n  🎯 Top Improvements:")
        for s in o["top_suggestions"]:
            lines.append(f"    • {s}")

    # Subject
    lines.append(f"\n  ─── SUBJECT LINE ───")
    lines.append(f"  Score: {subj_a['score']}/100")
    lines.append(f"  Length: {subj_a['length']} chars {'✅' if 30 <= subj_a['length'] <= 55 else '⚠'}")
    lines.append(f"  Personalization: {'✅' if subj_a.get('has_personalization') else '❌ Missing'}")
    if subj_a.get('suggestions'):
        for s in subj_a['suggestions']:
            lines.append(f"    • {s}")

    # Spam
    lines.append(f"\n  ─── SPAM ANALYSIS ───")
    lines.append(f"  Risk Level: {spam['risk_level'].upper()}  |  Score: {spam['score']}/100")
    lines.append(f"  Trigger words found: {spam['total_triggers']}")
    for cat, triggers in spam.get("by_category", {}).items():
        if cat != "all_caps_warning":
            lines.append(f"    {cat}: {', '.join(triggers)}")

    # Readability
    lines.append(f"\n  ─── READABILITY ───")
    lines.append(f"  Flesch Reading Ease: {read_a['flesch_reading_ease']}  ({read_a['level']})")
    lines.append(f"  Grade Level: {read_a['flesch_kincaid_grade']}")
    lines.append(f"  Avg words/sentence: {read_a['avg_words_per_sentence']}")
    lines.append(f"  Long word ratio: {read_a['long_word_pct']}%")

    # Structure
    lines.append(f"\n  ─── STRUCTURE ───")
    lines.append(f"  Greeting: {'✅' if struct_a['has_greeting'] else '❌'}")
    lines.append(f"  CTA:      {'✅' if struct_a['has_cta'] else '❌'}")
    lines.append(f"  Sign-off: {'✅' if struct_a['has_signoff'] else '❌'}")
    lines.append(f"  Personalization tokens: {'✅' if struct_a['has_personalization_tokens'] else '❌'}")
    lines.append(f"  Word count: {struct_a['word_count']}  |  Paragraphs: {struct_a['paragraph_count']}")

    # Sentiment
    lines.append(f"\n  ─── TONE ───")
    lines.append(f"  Mood: {sent_a['tone'].title()}  (Pos: {sent_a['positive_words']}, Neg: {sent_a['negative_words']})")

    lines.append("\n" + "=" * 68)
    lines.append("  Part of the AI Revenue Toolkit bundle  |  https://tennie321.github.io/ai-revenue-toolkit/")
    lines.append("=" * 68)

    return "\n".join(lines)


def analyze_file(filepath: str) -> Dict:
    """Read an email from a file and analyze it."""
    with open(filepath, "r") as f:
        content = f.read()

    # Try to split subject/body
    lines = content.split("\n")
    subject = ""
    body = content
    for i, line in enumerate(lines):
        if line.lower().startswith("subject:"):
            subject = line.split(":", 1)[1].strip()
            body = "\n".join(lines[i+1:])
            break

    return full_analysis(subject, body)


def batch_analyze(directory: str, output_csv: Optional[str] = None) -> None:
    """Analyze all .txt and .md files in a directory."""
    path = Path(directory)
    if not path.is_dir():
        print(f"Error: '{directory}' is not a directory.")
        return

    files = list(path.glob("*.txt")) + list(path.glob("*.md"))
    if not files:
        print(f"No .txt or .md files found in '{directory}'.")
        return

    results = []
    for f in files:
        print(f"Analyzing: {f.name}...")
        report = analyze_file(str(f))
        results.append({"file": f.name, **report["overall"]})
        results[-1]["spam_triggers"] = report["spam_analysis"]["total_triggers"]
        results[-1]["readability_score"] = report["readability_analysis"]["flesch_reading_ease"]
        results[-1]["subject_score"] = report["subject_analysis"]["score"]

    if output_csv and results:
        keys = results[0].keys()
        with open(output_csv, "w", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=keys)
            writer.writeheader()
            writer.writerows(results)
        print(f"\nBatch results saved to: {output_csv}")

    # Summary
    avg_score = sum(r["score"] for r in results) / len(results)
    print(f"\nBatch complete: {len(results)} files analyzed. Average score: {avg_score:.1f}/100")


# ── Template library (built-in samples to test against) ──
TEMPLATES = {
    "good": {
        "subject": "Quick question about {company}'s workflow automation",
        "body": """Hi {name},

I've been following {company} and noticed you're doing some interesting work in {industry}.

We help agencies like yours automate repetitive client workflows — cutting delivery time by 40% while maintaining quality.

Would you be open to a 15-minute call to see if this fits your current operations?

Best,
{your_name}
"""
    },
    "needs_work": {
        "subject": "AMAZING OFFER!!! Don't Miss Out On This FREE Opportunity!!!",
        "body": """Hello Sir/Madam,

I am writing to inform you about a UNIQUE and EXCLUSIVE opportunity that will revolutionize your business! This is NOT SPAM - we are a LEGITIMATE business offering GUARANTEED results!

Our incredible, life-changing solution will DOUBLE your profits INSTANTLY!!! You won't believe the AMAZING results our clients have achieved!!!

ACT NOW - this offer EXPIRES SOON!!! Limited time only!!!

Click here to get started: www.example.com/free-money

Call NOW to speak with our representative!

Sincerely,
A Friendly Businessman
"""
    },
}


def interactive_mode() -> None:
    """Interactive analysis prompt."""
    print("=" * 68)
    print("  Agency Email Deliverability & Copy Quality Analyzer")
    print("  Interactive Mode — paste or type your email below.")
    print("  Type 'DONE' on a blank line when finished.")
    print("=" * 68)

    print("\n📧 Subject line:")
    subject = input("> ").strip()

    print("\n📝 Email body (paste it, then type 'DONE' on its own line):")
    body_lines = []
    while True:
        try:
            line = input()
            if line.strip().upper() == "DONE":
                break
            body_lines.append(line)
        except (EOFError, KeyboardInterrupt):
            break
    body = "\n".join(body_lines)

    if not body.strip() and not subject.strip():
        print("\nNo input provided. Running sample analysis instead...\n")
        sample = TEMPLATES["good"]
        report = full_analysis(sample["subject"], sample["body"])
        print(print_report(report))
        return

    report = full_analysis(subject, body)
    print("\n" + print_report(report))


def demo_mode() -> None:
    """Run analysis on sample templates to showcase the tool."""
    print("📋 Sample 1: Well-written cold email")
    print("-" * 50)
    r1 = full_analysis(TEMPLATES["good"]["subject"], TEMPLATES["good"]["body"])
    print(print_report(r1))

    print("\n\n📋 Sample 2: Poorly written (spammy) cold email")
    print("-" * 50)
    r2 = full_analysis(TEMPLATES["needs_work"]["subject"], TEMPLATES["needs_work"]["body"])
    print(print_report(r2))


def cli() -> None:
    """CLI entry point."""
    import argparse

    parser = argparse.ArgumentParser(
        description="Agency Email Deliverability & Copy Quality Analyzer",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  %(prog)s -f email.txt                     # analyze a file
  %(prog)s -s "Subject" -b "Email body..."  # inline analysis
  %(prog)s --interactive                     # interactive mode
  %(prog)s --demo                            # showcasing with samples
  %(prog)s --batch ./emails/ -o results.csv  # batch analyze directory
  %(prog)s -f email.txt --json               # JSON output
        """
    )
    parser.add_argument("-f", "--file", help="Path to email file (subject: line optional)")
    parser.add_argument("-s", "--subject", help="Subject line (inline mode)")
    parser.add_argument("-b", "--body", help="Email body text (inline mode)")
    parser.add_argument("-i", "--interactive", action="store_true", help="Interactive prompt")
    parser.add_argument("--demo", action="store_true", help="Run demonstration with samples")
    parser.add_argument("--batch", metavar="DIR", help="Analyze all .txt/.md files in a directory")
    parser.add_argument("-o", "--output", help="Output file (batch mode: CSV; single: JSON with --json)")
    parser.add_argument("--json", action="store_true", help="Output as JSON")

    args = parser.parse_args()

    if args.demo:
        demo_mode()
        return

    if args.interactive:
        interactive_mode()
        return

    if args.batch:
        batch_analyze(args.batch, args.output)
        return

    if args.file:
        report = analyze_file(args.file)
    elif args.subject or args.body:
        report = full_analysis(args.subject or "", args.body or "")
    else:
        # Default: interactive
        interactive_mode()
        return

    output = print_report(report, "json" if args.json else "pretty")
    print(output)

    if args.output and args.json:
        with open(args.output, "w") as f:
            json.dump(report, f, indent=2)
        print(f"\nReport saved to: {args.output}")
    elif args.output and not args.json:
        with open(args.output, "w") as f:
            f.write(output)
        print(f"\nReport saved to: {args.output}")


if __name__ == "__main__":
    cli()