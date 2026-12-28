// [iamfish-switch-runtime] Facade that LocalPlatform calls instead of System.IO. Picks the store once per process.
namespace IAF.Switch
{
    public static class IamFishSwitchFiles
    {
        private static readonly IIamFishSaveStore _store = CreateStore();

        public static bool Exists(string path)
        {
            return _store.Exists(path);
        }

        public static string ReadAllText(string path)
        {
            return _store.ReadAllText(path);
        }

        public static void WriteAllText(string path, string text)
        {
            _store.WriteAllText(path, text);
        }

        public static void Delete(string path)
        {
            _store.Delete(path);
        }

#if IAMFISH_SWITCH_SHIM
        private static IIamFishSaveStore CreateStore()
        {
            return new IamFishNativeSaveStore();
        }
#else
        private static IIamFishSaveStore CreateStore()
        {
            return new IamFishDiskSaveStore();
        }
#endif
    }
}
