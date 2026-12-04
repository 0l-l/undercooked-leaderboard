using System;
using System.Collections;
using System.Collections.Generic;
using System.IO;
using System.Text;
using UnityEngine;
using UnityEngine.Networking;

namespace Undercooked
{
    // Sends the dish count of every finished round to the festival leaderboard server
    // (server.py in the undercooked-leaderboard repo). Players then add their name and
    // player count on the leaderboard's sign-up page.
    //
    // Added to the KitchenGame object in code at startup, so no scene or prefab edit is needed.
    // If the server is not running, rounds wait in a queue and are sent once it starts.
    // Every round is also appended to leaderboard-rounds.csv in Application.persistentDataPath as a backup.
    //
    // Server address: http://127.0.0.1:8000 by default (the same PC).
    // Override when launching a build:  Undercooked.exe -leaderboard http://192.168.1.20:8000
    public sealed class LeaderboardReporter : MonoBehaviour
    {
        [Tooltip("Address of server.py. Plain http works for localhost / 127.0.0.1 without changing Player settings.")]
        public string serverUrl = "http://127.0.0.1:8000";
        [Tooltip("Skip rounds where nobody served a dish.")]
        public bool skipEmptyRounds = true;
        [Tooltip("Seconds between retries while the server is unreachable.")]
        public float retrySeconds = 10f;

        private KitchenGame game;
        private KitchenRound reportedRound;
        private readonly Queue<string> pending = new Queue<string>();
        private bool sending;

        [RuntimeInitializeOnLoadMethod(RuntimeInitializeLoadType.AfterSceneLoad)]
        private static void Install()
        {
            if (FindAnyObjectByType<LeaderboardReporter>() != null) return;
            KitchenGame kitchen = FindAnyObjectByType<KitchenGame>();
            if (kitchen != null) kitchen.gameObject.AddComponent<LeaderboardReporter>();
        }

        private void Awake()
        {
            game = GetComponent<KitchenGame>();
            if (game == null) game = FindAnyObjectByType<KitchenGame>();
            string fromCommandLine = CommandLineValue("-leaderboard");
            if (!string.IsNullOrWhiteSpace(fromCommandLine)) serverUrl = fromCommandLine.Trim();
            serverUrl = serverUrl.TrimEnd('/');
        }

        private void Update()
        {
            KitchenSession session = game != null ? game.Session : null;
            if (session == null) return;

            // The results screen only follows a scored, timed round (never the tutorial),
            // and each KitchenRound object is one play-through, so report it exactly once.
            if (session.Phase == KitchenPhase.Results && session.Round != reportedRound)
            {
                reportedRound = session.Round;
                Report(session.Round);
            }

            if (!sending && pending.Count > 0) StartCoroutine(SendQueue());
        }

        private void Report(KitchenRound round)
        {
            string level = round.Level != null ? round.Level.displayName : "";
            if (round.TeamPlay)
            {
                // Versus maps: each team gets its own entry to claim.
                foreach (TeamState team in round.Teams) Enqueue(team.Servings, level, team.DisplayName);
            }
            else Enqueue(round.Servings, level, "");
        }

        private void Enqueue(int dishes, string level, string team)
        {
            if (skipEmptyRounds && dishes <= 0) return;
            pending.Enqueue("{\"dishes\":" + dishes + ",\"level\":\"" + Escape(level) + "\",\"team\":\"" + Escape(team) + "\"}");
            Backup(dishes, level, team);
        }

        private IEnumerator SendQueue()
        {
            sending = true;
            while (pending.Count > 0)
            {
                using var request = new UnityWebRequest(serverUrl + "/api/rounds", UnityWebRequest.kHttpVerbPOST)
                {
                    uploadHandler = new UploadHandlerRaw(Encoding.UTF8.GetBytes(pending.Peek())),
                    downloadHandler = new DownloadHandlerBuffer(),
                    timeout = 5,
                };
                request.SetRequestHeader("Content-Type", "application/json");
                yield return request.SendWebRequest();

                if (request.result == UnityWebRequest.Result.Success)
                {
                    pending.Dequeue();
                }
                else if (request.responseCode == 400)
                {
                    Debug.LogWarning("Leaderboard rejected a round: " + request.downloadHandler.text);
                    pending.Dequeue();
                }
                else
                {
                    Debug.LogWarning($"Leaderboard server not reachable at {serverUrl} ({request.error}). " +
                                     $"{pending.Count} round(s) waiting; retrying in {retrySeconds}s.");
                    yield return new WaitForSecondsRealtime(retrySeconds);
                }
            }
            sending = false;
        }

        private static void Backup(int dishes, string level, string team)
        {
            try
            {
                string path = Path.Combine(Application.persistentDataPath, "leaderboard-rounds.csv");
                bool isNew = !File.Exists(path);
                using var writer = new StreamWriter(path, append: true, Encoding.UTF8);
                if (isNew) writer.WriteLine("time,dishes,level,team");
                writer.WriteLine($"{DateTime.Now:yyyy-MM-dd HH:mm:ss},{dishes},\"{level.Replace("\"", "'")}\",\"{team.Replace("\"", "'")}\"");
            }
            catch (Exception exception)
            {
                Debug.LogWarning("Could not write leaderboard backup: " + exception.Message);
            }
        }

        private static string Escape(string text)
        {
            if (string.IsNullOrEmpty(text)) return "";
            var builder = new StringBuilder(text.Length);
            foreach (char c in text)
            {
                if (c == '"' || c == '\\') builder.Append('\\').Append(c);
                else if (c < ' ') builder.Append(' ');
                else builder.Append(c);
            }
            return builder.ToString();
        }

        private static string CommandLineValue(string flag)
        {
            string[] args = Environment.GetCommandLineArgs();
            for (int i = 0; i < args.Length - 1; i++)
                if (string.Equals(args[i], flag, StringComparison.OrdinalIgnoreCase)) return args[i + 1];
            return null;
        }
    }
}
