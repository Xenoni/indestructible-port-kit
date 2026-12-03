using System;

// UnityEngine.RPC (the [RPC] attribute of Unity's old networking system) no longer exists.
// Photon (classic PUN) looks for it through reflection in NetworkingPeer, so it is defined here.
[AttributeUsage(AttributeTargets.Method, AllowMultiple = false)]
public class RPC : Attribute
{
}
