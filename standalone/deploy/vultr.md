# Running Whisper Chain on a Vultr server

This is a set of notes. No Vultr account was used to test it, and nothing here has been run on a Vultr machine.

The Python app on port 8470 has no sign in. If you bind it to `0.0.0.0` on a public server, anyone who finds the port can read and change every chain. Put it behind a firewall rule that only lets your own address in, or behind a reverse proxy that asks for a login, before you do that.

1. Create a Cloud Compute instance (Ubuntu 24.04 is enough, the smallest plan runs it) and add your SSH key.
2. In the Vultr firewall group, allow port 22 and port 8470 from your own IP only.
3. On the server: `sudo apt install -y docker.io unzip`, copy the zip across with `scp`, unzip it, then build with `docker build -f deploy/Dockerfile -t whisperchain .`
4. Run it with your keys passed as environment variables, not baked into the image:
   `docker run -d --restart unless-stopped -p 8470:8470 -v whisper-data:/data --env-file .env whisperchain`
   Leave `WHISPER_OFFLINE_ONLY` set to `1` if you want the server to make no cloud calls at all.
5. Set `TIGER_DATABASE_URL` in the same env file to keep session records in Tiger Cloud instead of the local SQLite file. Recordings stay on the server's disk either way.
6. Open `http://YOUR_SERVER_IP:8470` from the allowed address.

The Dockerfile in this folder installs `psycopg[binary]` so the Tiger option works inside the container. The Mastra page on port 4111 is not part of this image.
