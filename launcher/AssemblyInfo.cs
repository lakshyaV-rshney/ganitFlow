using System.Reflection;

#if UNINSTALLER
[assembly: AssemblyTitle("ganitFlow Uninstaller")]
[assembly: AssemblyDescription("Cleanly removes ganitFlow Desktop Studio runtime and shortcuts.")]
#elif EDITION_CLOUD
[assembly: AssemblyTitle("ganitFlow Cloud Lite")]
[assembly: AssemblyDescription("ganitFlow Cloud Lite — Textbook-Grounded AI to Verified Manim Explainers")]
#elif EDITION_OFFLINE
[assembly: AssemblyTitle("ganitFlow 100% Offline")]
[assembly: AssemblyDescription("ganitFlow 100% Offline — Local Ollama + Edge-TTS Manim Explainer Studio")]
#else
[assembly: AssemblyTitle("ganitFlow Desktop Studio")]
[assembly: AssemblyDescription("ganitFlow Full Studio — Textbook-Grounded AI to Verified Manim Explainers")]
#endif

[assembly: AssemblyProduct("ganitFlow")]
[assembly: AssemblyCompany("Lakshya Varshney")]
[assembly: AssemblyCopyright("Copyright (c) 2026 Lakshya Varshney (MIT License)")]
[assembly: AssemblyTrademark("https://ganitflow.vercel.app")]
[assembly: AssemblyVersion("1.2.1.0")]
[assembly: AssemblyFileVersion("1.2.1.0")]
[assembly: AssemblyInformationalVersion("1.2.1")]
