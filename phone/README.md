# Connect by internet

Open a new inspection and select **Connect phone over internet**. Visit
https://shivamfr17.github.io/Panel-Guard-Ai/phone/ from a current phone browser.
Enter the six digits within three minutes, compare the eight characters on both
screens, then approve only a match on the PC. Choose an available scan mode, take
or select a photo and tap **Send and scan**. Leave both sides open until results
arrive. Start a new code for another photo. Stop phone cancels a pending transfer.

The phone creates a JPEG copy up to 2048 pixels on the long edge, under 2 MB.
The desktop stores a re-encoded copy with the inspection. Keep the original on
the phone. Only use authorized photographs. Internet mode sends encrypted images
and results through a separate Supabase project. Session timing, mode names,
network addresses and payload sizes are not concealed from hosting providers.
The local QR feature remains independent. No PC inbound port is needed in internet mode.

## Operations

- GitHub Pages serves phone/index.html from the gh-pages branch. Keep that copy
  in sync when publishing changes. Only the Supabase publishable key belongs here.
- relay.sql defines the private tables, restricted RPC and minute cleanup job.
  The service permits 20 simultaneous sessions and 60 total open, lookup and
  join attempts per minute. Free-tier quotas and project pauses can affect service.
- Each pair has separate random PC and phone credentials. The phone wraps a
  fresh AES-GCM key using the PC's ephemeral RSA-OAEP public key. Check digits
  on both screens before approval. The relay clears uploaded ciphertext after
  PC receipt and removes the session after result acknowledgement. Abandoned
  sessions expire after ten minutes, with deletion on the next cleanup run.
- Use a current browser with Web Crypto. If pairing fails or the session closes,
  start a fresh code. AI runs on the PC. An empty detection can miss damage.
