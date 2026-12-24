namespace IronSkies.FlightModel.Aircraft;

/// <summary>What a pilot should be told about ice.</summary>
public enum IceNotice
{
    None,
    Forming,
    Heavy,
    Gone,
}

/// <summary>Says each stage of icing once, early enough to leave the cloud (spec 0087).</summary>
public struct IceWarning
{
    private const double Forming = 0.03, Heavy = 0.25, Gone = 0.01; // extra drag as a share
    private IceNotice _last;

    /// <summary>The next message, <see cref="IceNotice.None"/> most of the time.</summary>
    public IceNotice Update(double iceDragShare)
    {
        IceNotice now = iceDragShare >= Heavy ? IceNotice.Heavy
            : iceDragShare >= Forming ? IceNotice.Forming
            : iceDragShare <= Gone ? IceNotice.Gone
            : IceNotice.None;
        bool news = now switch
        {
            IceNotice.Heavy => _last != IceNotice.Heavy,
            IceNotice.Forming => _last is IceNotice.None or IceNotice.Gone,
            IceNotice.Gone => _last is IceNotice.Forming or IceNotice.Heavy,
            _ => false,
        };
        if (!news)
        {
            return IceNotice.None;
        }

        _last = now;
        return now;
    }
}
