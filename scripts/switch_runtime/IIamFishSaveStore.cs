// [iamfish-switch-runtime] Storage behind the save calls in LocalPlatform. Two implementations: disk and native.
namespace IAF.Switch
{
    public interface IIamFishSaveStore
    {
        bool Exists(string path);

        string ReadAllText(string path);

        void WriteAllText(string path, string text);

        void Delete(string path);
    }
}
