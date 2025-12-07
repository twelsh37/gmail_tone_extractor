# Gmail Tone Extractor

Extract text from your sent emails to analyze and define your writing tone.

## Quick Start

### 1. Install Dependencies

```bash
pip install -r requirements.txt
```

### 2. Set Up Google Cloud Credentials

1. Go to [Google Cloud Console](https://console.cloud.google.com/)
2. Create a new project (or select existing)
3. **Enable Gmail API:**
   - Navigate to "APIs & Services" → "Library"
   - Search for "Gmail API"
   - Click "Enable"
4. **Create OAuth Credentials:**
   - Go to "APIs & Services" → "Credentials"
   - Click "Create Credentials" → "OAuth client ID"
   - If prompted, configure the OAuth consent screen first:
     - Choose "External" user type
     - Fill in app name (e.g., "Tone Extractor")
     - Add your email as a test user
   - Select "Desktop app" as application type
   - Download the JSON file
   - **Rename it to `credentials.json`** and place in this directory

### 3. Run the Script

```bash
python gmail_tone_extractor.py
```

On first run, a browser window will open for Google authentication. Grant the requested permissions.

## Output

The script creates `TONE.md` containing:
- Your email text (reply portions only, quoted text removed)
- Metadata (date, subject, recipient)
- A ready-to-use prompt for AI tone analysis

## Configuration

Edit these variables at the top of `gmail_tone_extractor.py`:

```python
MAX_EMAILS = 500      # Number of emails to process
OUTPUT_FILE = "TONE.md"  # Output filename
```

## How It Works

1. **Authentication**: Uses OAuth 2.0 for secure Gmail access (read-only)
2. **Fetching**: Retrieves emails from your Sent folder
3. **Extraction**: Parses email bodies, removing:
   - Quoted original messages (`>` lines)
   - "On [date], [person] wrote:" blocks
   - Forwarded message headers
   - Email signatures
   - Gmail/Outlook quote markers
4. **Output**: Saves clean text to markdown for analysis

## Using Your Tone Profile

After generating `TONE.md`:

1. Review and remove any sensitive/personal information
2. Share with an AI assistant along with the included analysis prompt
3. Save the resulting tone profile
4. Use the profile when asking AI to draft emails in your style

### Example Prompt for Future Emails

```
Here is my tone profile: [paste analysis]

Please draft an email to [recipient] about [topic] in my writing style.
```

## Privacy & Security

- **Read-only access**: The script only reads emails, never modifies or sends
- **Local storage**: All data stays on your machine
- **Token file**: `token.pickle` stores your auth token locally—keep it secure
- **Review output**: Always review `TONE.md` before sharing with any AI

## Troubleshooting

### "credentials.json not found"
Download OAuth credentials from Google Cloud Console.

### "Access blocked: This app's request is invalid"
Ensure OAuth consent screen is configured with your email as a test user.

### "Insufficient permission"
Re-run and ensure you grant Gmail read permissions when prompted.

### Rate limits
Google may rate-limit requests. The script handles pagination, but if issues persist, reduce `MAX_EMAILS`.
