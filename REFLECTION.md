# Reflections

### 1. Weakest Part & Why I Left It That Way

The weakest part of the implemented API architecture is the volatile, in-memory state management used for song ratings. Currently, the rate_song endpoint mutates a shared list and global dictionary in-place without any persistent storage, validation mechanisms, or thread safety. I chose to leave it this way because introducing a fully-fledged database like PostgreSQL would overcomplicate the immediate scope of this code review and data normalization exercise. Consequently, all user ratings will be permanently lost every time the application restarts. Furthermore, modifying state directly within a cached data object remains highly vulnerable to race conditions under load.

### 2. Where AI Saved the Most Time & Where It Cost Me

The AI coding assistant proved incredibly valuable for rapidly scaffolding the REST API contracts and generating standardized Markdown documentation. It was particularly efficient at mapping out endpoints, identifying necessary query parameters, and structuring the JSON response envelopes for pagination. However, the AI-generated code nearly led me astray during the implementation of the pagination and sorting logic within the get_songs endpoint. Specifically, the AI mistakenly sliced the raw dataset before applying the sort algorithm, which meant sorting was only applied to a small, arbitrary window rather than ordering the global catalog. Additionally, the AI's naive mathematical approach to handling a 1-indexed page completely skipped indices 0 through 9, making the true first page of data utterly unreachable.

### 3. What Surprised Me in the Data & What I Chose Not to Fix

I was genuinely surprised by the physical impossibilities hiding in the raw catalog, such as the danceability metric reaching 1.42 at row index 3 in songs_part1, which clearly violates the bounded 0–1 probability range. Additionally, finding multiple distinct tracks identically named "Perfect" at indices 4 and 12 in songs_part2.json was unexpected. I explicitly chose not to merge or deduplicate these identically named tracks. Because they possessed unique id values, keeping them as distinct entities prevents the destruction of valid variations like remixes, remasters, or acoustic versions of a song.

### 4. What Breaks First in Production Monday

In a real production environment, the duration_stats endpoint will instantly crash with an unhandled ZeroDivisionError if the dataset is completely empty. Moreover, the load_songs function hardcodes a relative path to songs.json relying on the Current Working Directory, guaranteeing a fatal FileNotFoundError if the server boots from a different root. Under concurrent load, the use of a mutable default argument for lazy initialization will inevitably cause severe race conditions and data corruption across multiple ASGI workers. Finally, any missing duration fields or None values will trigger immediate TypeError or KeyError exceptions, bringing down the statistics endpoint entirely.