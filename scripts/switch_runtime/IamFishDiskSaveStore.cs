// [iamfish-switch-runtime] System.IO save store, used on every build without IAMFISH_SWITCH_SHIM. Same behaviour as before the patch.
using System.IO;

namespace IAF.Switch
{
    public sealed class IamFishDiskSaveStore : IIamFishSaveStore
    {
        public bool Exists(string path)
        {
            return File.Exists(path);
        }

        public string ReadAllText(string path)
        {
            return File.ReadAllText(path);
        }

        public void WriteAllText(string path, string text)
        {
            File.WriteAllText(path, text);
        }

        public void Delete(string path)
        {
            if (File.Exists(path))
            {
                File.Delete(path);
            }
        }
    }
}
