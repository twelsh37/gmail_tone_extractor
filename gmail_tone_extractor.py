#!/usr/bin/env python3
"""
Gmail Sent Email Extractor for Tone Analysis
=============================================
This script extracts the text YOU wrote in your sent emails (excluding quoted 
original messages) and saves it to TONE.md for tone analysis.

Setup Instructions:
1. Go to https://console.cloud.google.com/
2. Create a new project (or select existing)
3. Enable the Gmail API:
   - Go to "APIs & Services" > "Library"
   - Search for "Gmail API" and enable it
4. Create OAuth 2.0 credentials:
   - Go to "APIs & Services" > "Credentials"
   - Click "Create Credentials" > "OAuth client ID"
   - Choose "Desktop app"
   - Download the JSON file and save as "credentials.json" in this directory
5. Run this script - it will open a browser for authentication
"""

import os
import re
import base64
import pickle
import argparse
from datetime import datetime
from typing import Optional
from pathlib import Path

# Google API imports
from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow
from googleapiclient.discovery import build
from googleapiclient.errors import HttpError

# Email parsing
from email import message_from_bytes
from email.utils import parsedate_to_datetime
from bs4 import BeautifulSoup

# Gmail API scope - readonly access to messages
SCOPES = ['https://www.googleapis.com/auth/gmail.readonly']

# Configuration
DEFAULT_MAX_EMAILS = 500  # Default number of sent emails to process
OUTPUT_FILE = "TONE.md"


def get_gmail_service():
    """Authenticate and return Gmail API service."""
    creds = None
    
    # Check for existing token
    if os.path.exists('token.pickle'):
        with open('token.pickle', 'rb') as token:
            creds = pickle.load(token)
    
    # If no valid credentials, authenticate
    if not creds or not creds.valid:
        if creds and creds.expired and creds.refresh_token:
            creds.refresh(Request())
        else:
            if not os.path.exists('credentials.json'):
                print("\n❌ ERROR: credentials.json not found!")
                print("\nPlease follow these steps:")
                print("1. Go to https://console.cloud.google.com/")
                print("2. Create/select a project")
                print("3. Enable Gmail API")
                print("4. Create OAuth 2.0 credentials (Desktop app)")
                print("5. Download and save as 'credentials.json' in this directory")
                return None
            
            flow = InstalledAppFlow.from_client_secrets_file('credentials.json', SCOPES)
            creds = flow.run_local_server(port=0)
        
        # Save credentials for future use
        with open('token.pickle', 'wb') as token:
            pickle.dump(creds, token)
    
    return build('gmail', 'v1', credentials=creds)


def extract_reply_text(text: str) -> str:
    """
    Extract only the user's reply, removing quoted original messages.
    
    This handles common email reply patterns:
    - Lines starting with '>'
    - "On [date], [person] wrote:" blocks
    - "From: " forwarded headers
    - Gmail's quoted text patterns
    - Outlook-style separators
    """
    if not text:
        return ""
    
    lines = text.split('\n')
    reply_lines = []
    in_quote = False
    
    for i, line in enumerate(lines):
        stripped = line.strip()
        
        # Skip empty lines at the start
        if not reply_lines and not stripped:
            continue
        
        # Detect start of quoted content - "On ... wrote:" pattern
        if re.match(r'^On .+wrote:?\s*$', stripped, re.IGNORECASE):
            break
        
        # Detect "From: " header (forwarded/quoted)
        if re.match(r'^From:\s+.+@.+', stripped):
            break
        
        # Detect Gmail quote marker
        if stripped.startswith('---------- Forwarded message'):
            break
        
        # Detect Outlook-style separator
        if re.match(r'^_{10,}|^-{10,}', stripped):
            break
            
        # Detect "Original Message" markers
        if re.match(r'^\s*[-_]*\s*Original Message\s*[-_]*\s*$', stripped, re.IGNORECASE):
            break
        
        # Skip lines starting with '>' (quoted text)
        if stripped.startswith('>'):
            continue
        
        # Detect date/time + email pattern that precedes quotes
        if re.match(r'^\d{1,2}[/.-]\d{1,2}[/.-]\d{2,4}.*<.+@.+>', stripped):
            break
        
        # Detect "[mailto:" pattern
        if '[mailto:' in stripped.lower():
            break
        
        reply_lines.append(line)
    
    # Clean up trailing whitespace and signature markers
    result = '\n'.join(reply_lines).strip()
    
    # Remove common signature patterns at the end
    signature_patterns = [
        r'\n--\s*\n.*$',  # Standard signature delimiter
        r'\nSent from my (?:iPhone|iPad|Android|mobile).*$',
        r'\nGet Outlook for .*$',
    ]
    
    for pattern in signature_patterns:
        result = re.sub(pattern, '', result, flags=re.IGNORECASE | re.DOTALL)
    
    return result.strip()


def get_email_body(payload: dict) -> str:
    """Extract text body from email payload, handling multipart messages."""
    body_text = ""
    
    if 'body' in payload and payload['body'].get('data'):
        # Simple message with direct body
        body_text = base64.urlsafe_b64decode(payload['body']['data']).decode('utf-8', errors='ignore')
    
    elif 'parts' in payload:
        # Multipart message - look for text/plain first, then text/html
        plain_text = ""
        html_text = ""
        
        for part in payload['parts']:
            mime_type = part.get('mimeType', '')
            
            if mime_type == 'text/plain' and part.get('body', {}).get('data'):
                plain_text = base64.urlsafe_b64decode(part['body']['data']).decode('utf-8', errors='ignore')
            
            elif mime_type == 'text/html' and part.get('body', {}).get('data'):
                html_content = base64.urlsafe_b64decode(part['body']['data']).decode('utf-8', errors='ignore')
                # Convert HTML to text
                soup = BeautifulSoup(html_content, 'html.parser')
                
                # Remove quoted content in HTML (Gmail uses specific classes)
                for quote in soup.find_all(class_=re.compile(r'gmail_quote|moz-cite-prefix')):
                    quote.decompose()
                for blockquote in soup.find_all('blockquote'):
                    blockquote.decompose()
                
                html_text = soup.get_text(separator='\n')
            
            # Handle nested multipart
            elif mime_type.startswith('multipart/') and 'parts' in part:
                nested_text = get_email_body(part)
                if nested_text:
                    plain_text = nested_text
        
        body_text = plain_text if plain_text else html_text
    
    return body_text


def get_header_value(headers: list, name: str) -> str:
    """Get a specific header value from email headers."""
    for header in headers:
        if header['name'].lower() == name.lower():
            return header['value']
    return ""


def fetch_sent_emails(service, max_results: int) -> list:
    """Fetch sent emails from Gmail."""
    print(f"\n📧 Fetching up to {max_results} sent emails...")
    
    emails = []
    page_token = None
    
    try:
        while len(emails) < max_results:
            # Query sent folder
            results = service.users().messages().list(
                userId='me',
                labelIds=['SENT'],
                maxResults=min(100, max_results - len(emails)),
                pageToken=page_token
            ).execute()
            
            messages = results.get('messages', [])
            if not messages:
                break
            
            for msg in messages:
                if len(emails) >= max_results:
                    break
                    
                # Get full message
                full_msg = service.users().messages().get(
                    userId='me',
                    id=msg['id'],
                    format='full'
                ).execute()
                
                emails.append(full_msg)
                
                # Progress indicator
                if len(emails) % 50 == 0:
                    print(f"   Processed {len(emails)} emails...")
            
            page_token = results.get('nextPageToken')
            if not page_token:
                break
                
    except HttpError as error:
        print(f"❌ Error fetching emails: {error}")
    
    print(f"✅ Fetched {len(emails)} sent emails")
    return emails


def process_emails(emails: list) -> list:
    """Process emails and extract reply text."""
    print("\n🔍 Extracting your reply text (removing quoted content)...")
    
    processed = []
    
    for i, email in enumerate(emails):
        payload = email.get('payload', {})
        headers = payload.get('headers', [])
        
        # Get metadata
        subject = get_header_value(headers, 'Subject')
        to_addr = get_header_value(headers, 'To')
        date_str = get_header_value(headers, 'Date')
        
        # Parse date
        try:
            date = parsedate_to_datetime(date_str)
            date_formatted = date.strftime('%Y-%m-%d %H:%M')
        except:
            date_formatted = date_str[:20] if date_str else "Unknown date"
        
        # Get body text
        body = get_email_body(payload)
        
        # Extract just the reply portion
        reply_text = extract_reply_text(body)
        
        if reply_text and len(reply_text) > 10:  # Skip very short replies
            processed.append({
                'date': date_formatted,
                'subject': subject,
                'to': to_addr,
                'text': reply_text
            })
        
        # Progress
        if (i + 1) % 100 == 0:
            print(f"   Processed {i + 1}/{len(emails)} emails...")
    
    print(f"✅ Extracted meaningful text from {len(processed)} emails")
    return processed


def save_to_markdown(emails: list, output_file: str = OUTPUT_FILE):
    """Save extracted emails to markdown file."""
    print(f"\n📝 Saving to {output_file}...")
    
    with open(output_file, 'w', encoding='utf-8') as f:
        f.write("# My Email Writing Samples for Tone Analysis\n\n")
        f.write(f"*Extracted on: {datetime.now().strftime('%Y-%m-%d %H:%M')}*\n")
        f.write(f"*Total emails processed: {len(emails)}*\n\n")
        f.write("---\n\n")
        f.write("## Purpose\n\n")
        f.write("This document contains text extracted from my sent emails. ")
        f.write("Use this to analyze my writing tone, style, and communication patterns.\n\n")
        f.write("---\n\n")
        f.write("## Email Samples\n\n")
        
        for email in emails:
            f.write(f"**Subject:** {email['subject']}\n\n")
            f.write(email['text'])
            f.write("\n\n---\n\n")
        
        # Add tone analysis prompt
        f.write("## Tone Analysis Prompt\n\n")
        f.write("Use this prompt with an AI to analyze your tone:\n\n")
        f.write("```\n")
        f.write("Based on the email samples above, please analyze my writing tone and style.\n")
        f.write("Consider the following aspects:\n\n")
        f.write("1. **Formality Level**: How formal or casual is my writing?\n")
        f.write("2. **Sentence Structure**: Do I use short, punchy sentences or longer, complex ones?\n")
        f.write("3. **Vocabulary**: What's my typical vocabulary level? Any recurring words/phrases?\n")
        f.write("4. **Greeting/Closing Style**: How do I typically start and end emails?\n")
        f.write("5. **Directness**: Am I direct or do I soften requests?\n")
        f.write("6. **Warmth**: How warm or businesslike is my tone?\n")
        f.write("7. **Use of Humor**: Do I incorporate humor?\n")
        f.write("8. **Punctuation Habits**: Any notable patterns?\n\n")
        f.write("Please provide:\n")
        f.write("- A summary of my communication style\n")
        f.write("- Key characteristics to replicate when writing emails as me\n")
        f.write("- Example phrases that are typical of my style\n")
        f.write("```\n")
    
    print(f"✅ Saved to {output_file}")
    
    # Print file size
    size = os.path.getsize(output_file)
    if size > 1024 * 1024:
        print(f"   File size: {size / (1024*1024):.2f} MB")
    else:
        print(f"   File size: {size / 1024:.2f} KB")


def main():
    """Main function to orchestrate the extraction."""
    # Parse command line arguments
    parser = argparse.ArgumentParser(
        description='Extract sent emails from Gmail for tone analysis'
    )
    parser.add_argument(
        '-m', '--mail',
        type=int,
        default=DEFAULT_MAX_EMAILS,
        help=f'Number of emails to download (default: {DEFAULT_MAX_EMAILS})'
    )
    args = parser.parse_args()
    
    print("=" * 60)
    print("📬 Gmail Sent Email Extractor for Tone Analysis")
    print("=" * 60)
    
    # Authenticate
    print("\n🔐 Authenticating with Gmail...")
    service = get_gmail_service()
    
    if not service:
        return
    
    print("✅ Authentication successful!")
    
    # Fetch sent emails
    emails = fetch_sent_emails(service, args.mail)
    
    if not emails:
        print("\n❌ No sent emails found.")
        return
    
    # Process and extract reply text
    processed_emails = process_emails(emails)
    
    if not processed_emails:
        print("\n❌ No meaningful email content extracted.")
        return
    
    # Save to markdown
    save_to_markdown(processed_emails)
    
    print("\n" + "=" * 60)
    print("✨ Done! Your email writing samples are in TONE.md")
    print("=" * 60)
    print("\nNext steps:")
    print("1. Review TONE.md and remove any sensitive content")
    print("2. Use the included prompt to analyze your tone with an AI")
    print("3. Save the tone analysis to use when drafting future emails")


if __name__ == "__main__":
    main()
