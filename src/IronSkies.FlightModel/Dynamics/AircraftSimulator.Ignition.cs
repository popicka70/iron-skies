namespace IronSkies.FlightModel.Aircraft;

public sealed partial class AircraftSimulator
{
    /// <summary>True when at least one engine has its ignition / fuel-cock switch enabled (Spec 0132).</summary>
    public bool EngineIgnitionEnabled
    {
        get
        {
            for (int i = 0; i < _engineModels.Length; i++)
            {
                if (_engineModels[i].IgnitionEnabled)
                {
                    return true;
                }
            }

            return false;
        }
    }

    /// <summary>True when engine <paramref name="index"/> has its ignition switch enabled.</summary>
    public bool EngineIgnitionEnabledAt(int index) =>
        _engineModels[ClampEngineIndex(index)].IgnitionEnabled;

    /// <summary>True while any engine is running its starter crank / spool-up sequence.</summary>
    public bool AnyEngineStarting
    {
        get
        {
            for (int i = 0; i < _engineModels.Length; i++)
            {
                if (_engineModels[i].IsStarting)
                {
                    return true;
                }
            }

            return false;
        }
    }

    /// <summary>True while engine <paramref name="index"/> is cranking / spooling up.</summary>
    public bool EngineStartingAt(int index) =>
        _engineModels[ClampEngineIndex(index)].IsStarting;

    /// <summary>True when this aircraft carries at least one WW1 rotary engine (ADR-0072).</summary>
    public bool HasRotaryEngines
    {
        get
        {
            for (int i = 0; i < _engineConfigs.Length; i++)
            {
                if (_engineConfigs[i].IsRotary)
                {
                    return true;
                }
            }

            return false;
        }
    }

    /// <summary>True while engine <paramref name="index"/> has its rotary blip switch held (ignition momentarily grounded).</summary>
    public bool EngineBlipCutAt(int index) =>
        _engineModels[ClampEngineIndex(index)].BlipCut;

    /// <summary>Enables or disables ignition across all non-seized engines (Spec 0132).</summary>
    public void SetEngineIgnition(bool enabled)
    {
        for (int i = 0; i < _engineModels.Length; i++)
        {
            if (!enabled || !_engineModels[i].Seized)
            {
                _engineModels[i].IgnitionEnabled = enabled;
            }
        }
    }

    /// <summary>Toggles engine ignition ON/OFF across all engines; returns the new state.</summary>
    public bool ToggleEngineIgnition()
    {
        bool target = !EngineIgnitionEnabled;
        SetEngineIgnition(target);
        return target;
    }
}
