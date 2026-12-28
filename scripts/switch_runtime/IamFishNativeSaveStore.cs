// [iamfish-switch-runtime] Save store over iamfish_save_*. Files land in IAMFISH_DATA_ROOT/saves under the file name only.
#if IAMFISH_SWITCH_SHIM
using System.IO;
using System.Text;

namespace IAF.Switch
{
    public sealed class IamFishNativeSaveStore : IIamFishSaveStore
    {
        // Unity save slots are JSON dictionaries; 1 MiB is far above any real slot.
        private const int READ_CAPACITY = 1 << 20;

        public bool Exists(string path)
        {
            return IamFishSwitchNative.iamfish_save_exists(SaveName(path)) == 1;
        }

        public string ReadAllText(string path)
        {
            byte[] buffer = new byte[READ_CAPACITY];
            int length = IamFishSwitchNative.iamfish_save_read(SaveName(path), buffer, (UIntPtr)READ_CAPACITY);
            if (length < 0)
            {
                throw new IOException("iamfish_save_read failed for " + path);
            }
            if (length >= READ_CAPACITY)
            {
                throw new IOException("save is larger than 1 MiB: " + path);
            }
            return Encoding.UTF8.GetString(buffer, 0, length);
        }

        public void WriteAllText(string path, string text)
        {
            byte[] data = Encoding.UTF8.GetBytes(text);
            int written = IamFishSwitchNative.iamfish_save_write(SaveName(path), data, (UIntPtr)data.Length);
            if (written != data.Length)
            {
                throw new IOException("iamfish_save_write failed for " + path);
            }
        }

        public void Delete(string path)
        {
            if (IamFishSwitchNative.iamfish_save_remove(SaveName(path)) != 0)
            {
                throw new IOException("iamfish_save_remove failed for " + path);
            }
        }

        private static string SaveName(string path)
        {
            return Path.GetFileName(path);
        }
    }
}
#endif
