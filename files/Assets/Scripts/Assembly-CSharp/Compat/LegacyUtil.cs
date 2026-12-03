using UnityEngine;

// Compatibility with Unity 3.5 APIs that no longer exist.
public static class LegacyUtil
{
	// Unity 3.5: GameObject.SetActiveRecursively(bool) activated/deactivated the object
	// AND ALL its children (even the ones saved as inactive in the scene).
	// Modern Unity's GameObject.SetActive does NOT, which is why the menus came up empty.
	// (It's called SetActiveTree because GameObject.SetActiveRecursively still exists as an
	//  obsolete-error method and would take priority over any extension with that name.)
	public static void SetActiveTree(this GameObject go, bool state)
	{
		if (go == null)
		{
			return;
		}
		Transform t = go.transform;
		if (state)
		{
			// Children first and the parent last: by the time the parent activates, the whole tree
			// is already active and OnEnable finds its children (GetComponentInChildren skips
			// inactive ones). Unity 3.5 activated the whole tree before notifying anyone.
			for (int i = 0; i < t.childCount; i++)
			{
				t.GetChild(i).gameObject.SetActiveTree(true);
			}
			go.SetActive(true);
		}
		else
		{
			go.SetActive(false);
			for (int i = 0; i < t.childCount; i++)
			{
				t.GetChild(i).gameObject.SetActiveTree(false);
			}
		}
	}

	// Modern Unity forbids Destroy() on project assets in the Editor
	// ("Destroying assets is not permitted"). They are skipped in the Editor.
	public static void Destroy(Object o)
	{
		if (o == null)
		{
			return;
		}
#if UNITY_EDITOR
		if (UnityEditor.EditorUtility.IsPersistent(o))
		{
			return;
		}
#endif
		Object.Destroy(o);
	}
}
