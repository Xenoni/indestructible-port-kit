#if UNITY_WEBGL
// Port addition: UnityEngine.Caching (the asset bundle cache) doesn't exist in web builds, where the browser
// caches downloads itself. The game's DownloadManager only asks whether the cache is ready and whether a
// bundle is in it, so here it's always ready and holds nothing.
public static class Caching
{
	public static bool ready
	{
		get { return true; }
	}

	public static bool IsVersionCached(string url, int version)
	{
		return false;
	}
}
#endif
