using System.Collections.Generic;
using UnityEngine;

// Unity 3.5: a sound was 2D or 3D depending on its clip (the importer's "3D" option). In Unity 6 the AudioSource
// decides (spatialBlend). List of the clips the game had as 2D (generated from the .meta files, see fix_audio_2d.py),
// used to adjust AudioSources whose clip is assigned at runtime (music, abilities, power-ups...).
public static class LegacyAudio
{
	private static readonly HashSet<string> Clips2D = new HashSet<string>
	{
		"amb_desert",
		"click",
		"coins_counting_1",
		"defeat_stinger",
		"demolisher_engine_idle",
		"demolisher_engine_start",
		"dozer_engine_1",
		"dozer_engine_idle_1",
		"dozer_engine_start_1",
		"dozer_special_4",
		"gameplay1_full_mix",
		"gameplay2_full_mix",
		"gameplay3_full_mix",
		"garage_theme",
		"ghost_engine_1",
		"ghost_engine_start_1",
		"ghost_special_weapon",
		"hurricane_engine",
		"hurricane_engine_idle",
		"hurricane_engine_start",
		"ip_counting",
		"item_equiped_1",
		"item_purchased_1",
		"item_removed_1",
		"mantis_engine",
		"mantis_engine_idle",
		"mantis_engine_start",
		"paintjobs_spray_1",
		"pu_damage_1",
		"pu_repair_1",
		"pu_speed_1",
		"punisher_engine",
		"punisher_engine_idle",
		"punisher_engine_start",
		"punisher_mine_1",
		"ravager_AA",
		"ravager_engine",
		"ravager_engine_start",
		"refuel_1",
		"repair_3",
		"rl_1",
		"shooter_bomb_1",
		"sm_grnd",
		"spawn",
		"steamravager_engine_idle_1",
		"striker_airstrike_1",
		"stryker_engine",
		"stryker_engine_idle",
		"stryker_engine_start",
		"talent_click",
		"talent_learn",
		"thermodon_engine_1",
		"thermodon_engine_idle_1",
		"thermodon_engine_start_1",
		"vehicle_1",
		"vehicle_explode",
		"victory_stinger",
		"xp_counting",
		"zambezi_engine_1",
		"zambezi_engine_idle_1",
		"zambezi_engine_start_1"
	};

	public static bool Is2D(AudioClip clip)
	{
		return clip != null && Clips2D.Contains(clip.name);
	}

	// Sets the source to the mode its clip had in Unity 3.5. Unknown clips are left alone.
	public static void Apply(AudioSource source)
	{
		if (source != null && source.clip != null)
		{
			if (Clips2D.Contains(source.clip.name))
			{
				source.spatialBlend = 0f;
			}
		}
	}

	// AudioSource.PlayClipAtPoint that respects 2D clips (Unity always creates a 3D source).
	public static void PlayClipAtPoint(AudioClip clip, Vector3 position, float volume = 1f)
	{
		if (clip == null)
		{
			return;
		}
		GameObject go = new GameObject("One shot audio");
		go.transform.position = position;
		AudioSource source = go.AddComponent<AudioSource>();
		source.clip = clip;
		source.spatialBlend = Is2D(clip) ? 0f : 1f;
		source.volume = volume;
		source.Play();
		Object.Destroy(go, clip.length * ((Time.timeScale < 0.01f) ? 0.01f : Time.timeScale));
	}
}
