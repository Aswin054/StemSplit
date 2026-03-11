import os
from spleeter.separator import Separator

def process_songs():
    separator = Separator('spleeter:2stems')

    music_folder = 'music'
    output_folder = 'output'

    audio_extensions = ('.mp3', '.wav', '.flac', '.ogg', '.m4a')

    songs = [f for f in os.listdir(music_folder) if f.lower().endswith(audio_extensions)]

    if not songs:
        print("No audio files found in the 'music' folder.")
    else:
        print(f"Found {len(songs)} song(s) to process...\n")

        for song in songs:
            song_path = os.path.join(music_folder, song)
            print(f"Processing: {song}")

            separator.separate_to_file(song_path, output_folder)

            song_name = os.path.splitext(song)[0]

            print(f"✔ Done! Output saved to: {output_folder}/{song_name}/")
            print("   vocals.wav          (voice only)")
            print("   accompaniment.wav   (instrumental)\n")

        print("All songs processed successfully!")


if __name__ == "__main__":
    process_songs()