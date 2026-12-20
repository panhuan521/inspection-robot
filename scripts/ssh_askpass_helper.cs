using System;
using System.Text;

internal static class Program
{
    private static int Main()
    {
        string answer = Environment.GetEnvironmentVariable("PATROL_SSH_ANSWER");
        if (string.IsNullOrEmpty(answer))
        {
            return 1;
        }

        Console.OutputEncoding = new UTF8Encoding(false);
        Console.Out.WriteLine(answer);
        return 0;
    }
}
