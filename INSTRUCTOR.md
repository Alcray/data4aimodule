# Connect-4 instructor guide

Only share the public HTTPS link or student_kit.zip. The instructor folder, report and database are private.

- The projector uses http://127.0.0.1:8000/. Keep the Mac awake and the existing Cloudflare terminal open.
- Students choose a name and a private passphrase of 6 or more characters on their first valid upload. Tell them to save it and avoid reusing a real password. A name belongs to the first person to claim it. Verify names against attendance.
- One dataset is enough. Teams have unlimited attempts and can queue up to three files at once. One local worker trains and scores each dataset. The best successful score counts. The arena plays that model and never serves the instructor model.
- Run review_results.command off the projector for attempts, private notes and matches across teams. Matches ignore order and horizontal reflection. The shared starter is identified separately. A match is a prompt to ask for an explanation. It does not prove misconduct.
- For a new tunnel after the previous one closes, run ./start_exam.sh. The public address will change. The Mac stores the queue, submissions, team verifiers and results in ~/Library/Application Support/Data4AI-Connect4/exam.sqlite3. The local app and Python environment are in the same directory. A restart rebuilds the best models from their saved datasets.
- For a separate future class, stop the previous server first, then run EXAM_HOME="$HOME/Library/Application Support/Data4AI-Connect4/next-class" ./start_exam.sh with a fresh folder name. Use the same EXAM_HOME for the report.
- To end public access, stop the Cloudflare tunnel with Ctrl+C. The local server can remain available for review.
