# AI Image Studio Quick

Quick static version for Vercel.

## What this is

- Pure static site
- No backend
- Browser calls Gemini directly
- API key is stored in each device's local browser storage

## Local preview

```bash
cd /Users/a93775/Documents/Playground/ai-image-studio-quick
python3 -m http.server 4173
```

Then open:

- http://127.0.0.1:4173

## Deploy to Vercel

### Option 1: Fastest

1. Create a new Git repo with this folder, or copy this folder into an existing repo.
2. Push to GitHub.
3. Import the repo in Vercel.
4. Set the project root to `ai-image-studio-quick`.
5. Deploy.

### Option 2: Vercel CLI

```bash
cd /Users/a93775/Documents/Playground/ai-image-studio-quick
vercel
```

## Notes

- Desktop and phone each need to enter the Gemini API key once.
- This is convenient, but the API key is still exposed to the browser runtime.
- If you later want a safer setup, move Gemini calls to a Vercel serverless function.
