<div align="center">

🌍 Paths to Travel

Your Journey, Intelligently Planned.

An AI-powered, light-themed travel planning studio built with Python, Streamlit, Groq (openai/gpt-oss-20b), and ReportLab — designed to turn your trip preferences into clear, concise, day-by-day itineraries and downloadable PDF travel guides in seconds.

</div>

✨ Overview

Planning a trip usually means juggling scattered tabs for sightseeing, local transit, food, stays, packing, and budgeting. Paths to Travel simplifies everything into one fast, visually calm workspace inside a single self-contained app.py file.

Instead of slow, overloaded prompts or walls of generic chatbot text, the app uses a streamlined structured prompt tailored to Groq's openai/gpt-oss-20b, computes budget figures transparently with Pandas, and exports a clean, light-themed ReportLab PDF travel guide directly from memory.

🚀 Key Features

🌤️ Light-Themed Frosted UI: Clean Plus Jakarta Sans and Inter typography with bold, high-contrast black and white fonts over softly frosted cards for effortless readability.

🖼️ Ambient 10-Second Background Slideshow: Smooth CSS crossfade looping through 5 curated scenic travel backgrounds behind a balanced light veil—zero external image API overhead.

📅 Custom High-Contrast Calendar: Full-width stacked Start Date and End Date inputs with bold black text, paired with a very light sea green (#E6F9F5) calendar popup and a bold red (#DC2626) selected-date highlight.

⚡ Fast, To-the-Point AI Itineraries: Streamlined Groq (openai/gpt-oss-20b) prompts minimize latency and API overload while generating crisp Morning, Afternoon, and Evening schedules, meal picks, and rain backups for every day.💰 Transparent Budget Engine: Pandas-backed breakdown across Transportation, Accommodation, Food, Attractions, Local Transit, and Emergency Buffer—with per-person cost, daily average, share percentages, over-budget alerts, and saving tips.🏨 Stay, Food & Transit Hub: Categorized accommodation tiers (Budget / Mid-Range / Premium), must-try local dishes respecting dietary preferences, and practical arrival/local transport advice.🎒 Travel Essentials: Interactive packing checklist, safety & cultural etiquette tips, and a pre-departure booking checklist.🤖 Quick Trip Adjuster Chat: Context-aware st.chat_message assistant that answers follow-up questions and updates your itinerary JSON in place (e.g., "Make it cheaper", "Swap Day 2 for nature").📄 One-Click PDF & JSON Exports: Generates a clean, printable ReportLab PDF travel guide in memory (io.BytesIO) alongside a portable JSON download.
