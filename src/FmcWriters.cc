// File formats of the weighted events: CSV, HDF5, ROOT.

#include "fastmc/FmcOutput.hh"

#include "G4Exception.hh"
#include "G4SystemOfUnits.hh"

#include <fstream>

#ifdef FMC_WITH_HDF5
#include <hdf5.h>
#endif
#ifdef FMC_WITH_ROOT
#include "TFile.h"
#include "TNamed.h"
#include "TParameter.h"
#include "TROOT.h"
#include "TTree.h"
#endif

namespace
{
const char* ProcessName(const FmcRecord& record, const FmcSite& site)
{
  if (record.siteLabel != nullptr) return record.siteLabel;
  switch (site.process) {
    case FmcSite::Process::Other:
      return site.name.c_str();
    case FmcSite::Process::Compton:
      return "compt";
    case FmcSite::Process::Pair:
      return "conv";
    case FmcSite::Process::Absorption:
      break;
  }
  return "phot";
}

// ---------------------------------------------------------------------------
// CSV: one line per site, and a file <name>.meta.json. Simple and readable;
// the tables events and sites are merged, the path table is not written.
class CsvWriter : public FmcVWriter
{
  public:
    explicit CsvWriter(const std::string& name) : fName(name), fFile(name)
    {
      fFile.precision(9);
      fFile << "event,nscatter,site,weight,p1,p2,p3,p4,e0_keV,x0_mm,y0_mm,z0_mm,x_mm,y_mm,z_mm,"
               "edep_keV,process,npassive,tracked,edep_kernel_keV,index,nrayleigh,edep_nr_keV,pm,p_roulette\n";
    }

    void Write(long eventIndex, const FmcRecord& record) override
    {
      const auto& event = *record.event;
      const std::size_t nPassive = record.path != nullptr ? record.path->size() : 0;
      int index = 0;
      for (const auto& site : event.sites) {
        fFile << record.primary << "," << record.nScatter << "," << index++ << "," << event.weight
              << "," << event.p1 << "," << event.p2 << "," << event.p3 << "," << event.p4 << ","
              << record.energy / keV << "," << record.origin.x() / mm << ","
              << record.origin.y() / mm << "," << record.origin.z() / mm << ","
              << site.position.x() / mm << "," << site.position.y() / mm << ","
              << site.position.z() / mm << "," << site.deposit / keV << ","
              << ProcessName(record, site) << "," << nPassive << "," << (record.tracked ? 1 : 0)
              << "," << record.depositKernel / keV << "," << eventIndex << "," << event.nRayleigh
              << "," << site.depositNR / keV << "," << event.pm << "," << event.pRoulette << "\n";
      }
    }

    void Close(const FmcRunInfo& info) override
    {
      fFile.close();
      std::ofstream meta(fName + ".meta.json");
      meta.precision(9);
      meta << "{\n \"mode\": \"" << info.mode << "\",\n \"primaries\": " << info.primaries
           << ",\n \"kernel_calls\": " << info.kernelCalls << ",\n \"weighted_events\": "
           << info.weightedEvents << ",\n \"incomplete_rays\": " << info.incompleteRays
           << ",\n \"roulette_skipped\": " << info.rouletteSkipped
           << ",\n \"wall_seconds\": " << info.wallSeconds
           << ",\n \"settings\": {";
      bool first = true;
      for (const auto& [command, value] : info.settings) {
        meta << (first ? "\n" : ",\n") << "  \"" << command << "\": \"" << value << "\"";
        first = false;
      }
      meta << "\n }\n}\n";

      // Cross-sections of Geant4, in a file of their own: one row per value.
      if (info.physics != nullptr) {
        std::ofstream physics(fName + ".physics.csv");
        physics.precision(9);
        physics << "particle,material,density_g_cm3,process,energy_MeV,value_per_cm\n";
        const std::pair<const char*, const FmcPhysicsTables::Particle*> particles[] = {
          {"gamma", &info.physics->gamma}, {"neutron", &info.physics->neutron}};
        for (const auto& [name, particle] : particles) {
          for (const auto& material : particle->materials) {
            for (const auto& curve : material.curves) {
              for (std::size_t i = 0; i < particle->energy.size(); ++i) {
                physics << name << "," << material.name << "," << material.density << ","
                        << curve.process << "," << particle->energy[i] << "," << curve.value[i]
                        << "\n";
              }
            }
          }
        }
      }
    }

  private:
    std::string fName;
    std::ofstream fFile;
};

// Text columns are stored as an index into a list of names.
class NameList
{
  public:
    int Index(const std::string& name)
    {
      const auto found = fIndex.find(name);
      if (found != fIndex.end()) return found->second;
      const int index = static_cast<int>(fNames.size());
      fNames.push_back(name);
      fIndex[name] = index;
      return index;
    }
    const std::vector<std::string>& Names() const { return fNames; }

  private:
    std::vector<std::string> fNames;
    std::map<std::string, int> fIndex;
};

#ifdef FMC_WITH_HDF5
// ---------------------------------------------------------------------------
// HDF5: groups events, sites, path with one dataset per column; text columns
// as indices with the names in the attribute "names" of the dataset; run
// information as attributes of the file.
class Hdf5Writer : public FmcVWriter
{
  public:
    explicit Hdf5Writer(const std::string& name)
    {
      fFile = H5Fcreate(name.c_str(), H5F_ACC_TRUNC, H5P_DEFAULT, H5P_DEFAULT);
      if (fFile < 0) {
        G4Exception("FmcHdf5Writer", "fastmc040", FatalException,
                    ("Cannot create file " + name).c_str());
      }
      fEvents.Create(fFile, "events",
                     {{"event", true}, {"primary", true}, {"nscatter", true}, {"weight", false},
                      {"p1", false}, {"p2", false}, {"p3", false}, {"p4", false}, {"p_roulette", false},
                      {"particle", true}, {"e0", false}, {"x0", false}, {"y0", false},
                      {"z0", false}, {"volume0", true}, {"material0", true}, {"npassive", true},
                      {"nsites", true}, {"tracked", true}, {"edep_kernel", false},
                      {"nrayleigh", true}, {"pm", false}});
      fSites.Create(fFile, "sites",
                    {{"event", true}, {"site", true}, {"x", false}, {"y", false}, {"z", false},
                     {"edep", false}, {"process", true}, {"edep_nr", false}});
      fPath.Create(fFile, "path",
                   {{"event", true}, {"step", true}, {"x", false}, {"y", false}, {"z", false},
                    {"volume", true}, {"material", true}, {"process", true}, {"particle", true},
                    {"e_in", false}, {"e_out", false}});
    }

    void Write(long eventIndex, const FmcRecord& record) override
    {
      const auto& event = *record.event;
      const long nPassive = record.path != nullptr ? static_cast<long>(record.path->size()) : 0;
      fEvents.Row({double(eventIndex), double(record.primary), double(record.nScatter),
                   event.weight, event.p1, event.p2, event.p3, event.p4, event.pRoulette,
                   double(fParticles.Index(record.particle)), record.energy / keV,
                   record.origin.x() / mm, record.origin.y() / mm, record.origin.z() / mm,
                   double(fVolumes.Index(record.volume0)),
                   double(fMaterials.Index(record.material0)), double(nPassive),
                   double(event.sites.size()), record.tracked ? 1. : 0.,
                   record.depositKernel / keV, double(event.nRayleigh), event.pm});
      int index = 0;
      for (const auto& site : event.sites) {
        fSites.Row({double(eventIndex), double(index++), site.position.x() / mm,
                    site.position.y() / mm, site.position.z() / mm, site.deposit / keV,
                    double(fProcesses.Index(ProcessName(record, site))), site.depositNR / keV});
      }
      if (record.path != nullptr) {
        int step = 0;
        for (const auto& s : *record.path) {
          fPath.Row({double(eventIndex), double(step++), s.position.x() / mm, s.position.y() / mm,
                     s.position.z() / mm, double(fVolumes.Index(s.volume)),
                     double(fMaterials.Index(s.material)), double(fProcesses.Index(s.process)),
                     double(fParticles.Index(s.particle)), s.energyIn / keV, s.energyOut / keV});
        }
      }
    }

    void Close(const FmcRunInfo& info) override
    {
      fEvents.Flush();
      fSites.Flush();
      fPath.Flush();
      fEvents.Names("particle", fParticles);
      fEvents.Names("volume0", fVolumes);
      fEvents.Names("material0", fMaterials);
      fSites.Names("process", fProcesses);
      fPath.Names("volume", fVolumes);
      fPath.Names("material", fMaterials);
      fPath.Names("process", fProcesses);
      fPath.Names("particle", fParticles);
      fEvents.Close();
      fSites.Close();
      fPath.Close();
      TextAttribute(fFile, "mode", info.mode);
      TextAttribute(fFile, "units", "energies in keV, lengths in mm");
      NumberAttribute(fFile, "primaries", static_cast<double>(info.primaries));
      NumberAttribute(fFile, "kernel_calls", static_cast<double>(info.kernelCalls));
      NumberAttribute(fFile, "weighted_events", static_cast<double>(info.weightedEvents));
      NumberAttribute(fFile, "incomplete_rays", static_cast<double>(info.incompleteRays));
      NumberAttribute(fFile, "roulette_skipped", static_cast<double>(info.rouletteSkipped));
      NumberAttribute(fFile, "wall_seconds", info.wallSeconds);
      const hid_t group = H5Gcreate2(fFile, "settings", H5P_DEFAULT, H5P_DEFAULT, H5P_DEFAULT);
      for (const auto& [command, value] : info.settings) {
        // '/' separates groups in HDF5 names.
        std::string key = command;
        for (auto& c : key) {
          if (c == '/') c = '.';
        }
        TextAttribute(group, key.substr(1), value);
      }
      H5Gclose(group);
      if (info.physics != nullptr) WritePhysics(*info.physics);
      H5Fclose(fFile);
    }

  private:
    // Group physics: for gamma and neutron the energies (MeV) and per
    // material a group with one dataset per process (1/cm).
    void WritePhysics(const FmcPhysicsTables& tables)
    {
      const hid_t top = H5Gcreate2(fFile, "physics", H5P_DEFAULT, H5P_DEFAULT, H5P_DEFAULT);
      TextAttribute(top, "units", "energy in MeV, cross-sections in 1/cm, density in g/cm3");
      TextAttribute(top, "source",
                    "Geant4 tracking values: G4EmCalculator::GetCrossSectionPerVolume (gamma), "
                    "cross-section store of the hadronic processes (neutron)");
      const std::pair<const char*, const FmcPhysicsTables::Particle*> particles[] = {
        {"gamma", &tables.gamma}, {"neutron", &tables.neutron}};
      for (const auto& [name, particle] : particles) {
        if (particle->energy.empty()) continue;
        const hid_t group = H5Gcreate2(top, name, H5P_DEFAULT, H5P_DEFAULT, H5P_DEFAULT);
        Dataset(group, "energy", particle->energy);
        for (const auto& material : particle->materials) {
          const hid_t entry =
            H5Gcreate2(group, material.name.c_str(), H5P_DEFAULT, H5P_DEFAULT, H5P_DEFAULT);
          NumberAttribute(entry, "density", material.density);
          for (const auto& curve : material.curves) Dataset(entry, curve.process, curve.value);
          H5Gclose(entry);
        }
        H5Gclose(group);
      }
      H5Gclose(top);
    }

    static void Dataset(hid_t group, const std::string& name, const std::vector<double>& values)
    {
      const hsize_t size = values.size();
      const hid_t space = H5Screate_simple(1, &size, nullptr);
      const hid_t dataset = H5Dcreate2(group, name.c_str(), H5T_NATIVE_DOUBLE, space, H5P_DEFAULT,
                                       H5P_DEFAULT, H5P_DEFAULT);
      H5Dwrite(dataset, H5T_NATIVE_DOUBLE, H5S_ALL, H5S_ALL, H5P_DEFAULT, values.data());
      H5Dclose(dataset);
      H5Sclose(space);
    }

    static void TextAttribute(hid_t object, const std::string& name, const std::string& value)
    {
      const hid_t type = H5Tcopy(H5T_C_S1);
      H5Tset_size(type, std::max<std::size_t>(value.size(), 1));
      H5Tset_strpad(type, H5T_STR_NULLPAD);
      const hid_t space = H5Screate(H5S_SCALAR);
      const hid_t attribute = H5Acreate2(object, name.c_str(), type, space, H5P_DEFAULT, H5P_DEFAULT);
      const std::string padded = value.empty() ? std::string(1, '\0') : value;
      H5Awrite(attribute, type, padded.c_str());
      H5Aclose(attribute);
      H5Sclose(space);
      H5Tclose(type);
    }

    static void NumberAttribute(hid_t object, const std::string& name, double value)
    {
      const hid_t space = H5Screate(H5S_SCALAR);
      const hid_t attribute =
        H5Acreate2(object, name.c_str(), H5T_NATIVE_DOUBLE, space, H5P_DEFAULT, H5P_DEFAULT);
      H5Awrite(attribute, H5T_NATIVE_DOUBLE, &value);
      H5Aclose(attribute);
      H5Sclose(space);
    }

    // A table: one extendible dataset per column, filled through a buffer.
    struct Table
    {
      struct Column
      {
        std::string name;
        bool integer;
        hid_t dataset;
        std::vector<double> real;
        std::vector<long long> whole;
      };

      void Create(hid_t file, const char* name,
                  std::initializer_list<std::pair<const char*, bool>> columns)
      {
        group = H5Gcreate2(file, name, H5P_DEFAULT, H5P_DEFAULT, H5P_DEFAULT);
        const hsize_t zero = 0, unlimited = H5S_UNLIMITED, chunk = 65536;
        for (const auto& [columnName, integer] : columns) {
          const hid_t space = H5Screate_simple(1, &zero, &unlimited);
          const hid_t properties = H5Pcreate(H5P_DATASET_CREATE);
          H5Pset_chunk(properties, 1, &chunk);
          H5Pset_shuffle(properties);
          H5Pset_deflate(properties, 4);
          const hid_t dataset =
            H5Dcreate2(group, columnName, integer ? H5T_NATIVE_LLONG : H5T_NATIVE_DOUBLE, space,
                       H5P_DEFAULT, properties, H5P_DEFAULT);
          H5Pclose(properties);
          H5Sclose(space);
          this->columns.push_back({columnName, integer, dataset, {}, {}});
        }
      }

      void Row(std::initializer_list<double> values)
      {
        std::size_t i = 0;
        for (double value : values) {
          auto& column = columns[i++];
          if (column.integer) {
            column.whole.push_back(static_cast<long long>(value));
          }
          else {
            column.real.push_back(value);
          }
        }
        if (++buffered >= 65536) Flush();
      }

      void Flush()
      {
        if (buffered == 0) return;
        const hsize_t start = written, count = buffered, total = written + buffered;
        for (auto& column : columns) {
          H5Dset_extent(column.dataset, &total);
          const hid_t fileSpace = H5Dget_space(column.dataset);
          H5Sselect_hyperslab(fileSpace, H5S_SELECT_SET, &start, nullptr, &count, nullptr);
          const hid_t memorySpace = H5Screate_simple(1, &count, nullptr);
          if (column.integer) {
            H5Dwrite(column.dataset, H5T_NATIVE_LLONG, memorySpace, fileSpace, H5P_DEFAULT,
                     column.whole.data());
            column.whole.clear();
          }
          else {
            H5Dwrite(column.dataset, H5T_NATIVE_DOUBLE, memorySpace, fileSpace, H5P_DEFAULT,
                     column.real.data());
            column.real.clear();
          }
          H5Sclose(memorySpace);
          H5Sclose(fileSpace);
        }
        written = total;
        buffered = 0;
      }

      // The names of a text column, joined by newlines, as attribute of its dataset.
      void Names(const char* columnName, const NameList& names)
      {
        std::string joined;
        for (const auto& name : names.Names()) joined += (joined.empty() ? "" : "\n") + name;
        for (auto& column : columns) {
          if (column.name == columnName) TextAttribute(column.dataset, "names", joined);
        }
      }

      void Close()
      {
        for (auto& column : columns) H5Dclose(column.dataset);
        H5Gclose(group);
      }

      hid_t group = -1;
      std::vector<Column> columns;
      hsize_t written = 0;
      hsize_t buffered = 0;
    };

    hid_t fFile = -1;
    Table fEvents, fSites, fPath;
    NameList fParticles, fVolumes, fMaterials, fProcesses;
};
#endif

#ifdef FMC_WITH_ROOT
// ---------------------------------------------------------------------------
// ROOT: trees events, sites, path with the same columns; text columns as
// strings; run information as TParameter and TNamed objects in the file.
class RootWriter : public FmcVWriter
{
  public:
    explicit RootWriter(const std::string& name)
    {
      fFile = TFile::Open(name.c_str(), "RECREATE");
      if (fFile == nullptr || fFile->IsZombie()) {
        G4Exception("FmcRootWriter", "fastmc041", FatalException,
                    ("Cannot create file " + name).c_str());
      }
      fEvents = new TTree("events", "weighted events");
      fEvents->Branch("event", &fEvent);
      fEvents->Branch("primary", &fPrimary);
      fEvents->Branch("nscatter", &fNScatter);
      fEvents->Branch("weight", &fWeight);
      fEvents->Branch("p1", &fP[0]);
      fEvents->Branch("p2", &fP[1]);
      fEvents->Branch("p3", &fP[2]);
      fEvents->Branch("p4", &fP[3]);
      fEvents->Branch("pm", &fPm);
      fEvents->Branch("p_roulette", &fP[4]);
      fEvents->Branch("particle", &fParticle);
      fEvents->Branch("e0", &fE0);
      fEvents->Branch("x0", &fX);
      fEvents->Branch("y0", &fY);
      fEvents->Branch("z0", &fZ);
      fEvents->Branch("volume0", &fVolume);
      fEvents->Branch("material0", &fMaterial);
      fEvents->Branch("npassive", &fNPassive);
      fEvents->Branch("nsites", &fNSites);
      fEvents->Branch("tracked", &fTracked);
      fEvents->Branch("edep_kernel", &fEOut);
      fEvents->Branch("nrayleigh", &fNRayleigh);
      fSites = new TTree("sites", "energy deposits in the fiducial volume");
      fSites->Branch("event", &fEvent);
      fSites->Branch("site", &fIndex);
      fSites->Branch("x", &fX);
      fSites->Branch("y", &fY);
      fSites->Branch("z", &fZ);
      fSites->Branch("edep", &fE0);
      fSites->Branch("process", &fProcess);
      fSites->Branch("edep_nr", &fENR);
      fPath = new TTree("path", "scatters on the way to the fiducial volume");
      fPath->Branch("event", &fEvent);
      fPath->Branch("step", &fIndex);
      fPath->Branch("x", &fX);
      fPath->Branch("y", &fY);
      fPath->Branch("z", &fZ);
      fPath->Branch("volume", &fVolume);
      fPath->Branch("material", &fMaterial);
      fPath->Branch("process", &fProcess);
      fPath->Branch("particle", &fParticle);
      fPath->Branch("e_in", &fE0);
      fPath->Branch("e_out", &fEOut);
    }

    void Write(long eventIndex, const FmcRecord& record) override
    {
      const auto& event = *record.event;
      fEvent = eventIndex;
      fPrimary = record.primary;
      fNScatter = record.nScatter;
      fWeight = event.weight;
      fP[0] = event.p1;
      fP[1] = event.p2;
      fP[2] = event.p3;
      fP[3] = event.p4;
      fPm = event.pm;
      fP[4] = event.pRoulette;
      fParticle = record.particle;
      fE0 = record.energy / keV;
      fX = record.origin.x() / mm;
      fY = record.origin.y() / mm;
      fZ = record.origin.z() / mm;
      fVolume = record.volume0;
      fMaterial = record.material0;
      fNPassive = record.path != nullptr ? static_cast<int>(record.path->size()) : 0;
      fNSites = static_cast<int>(event.sites.size());
      fTracked = record.tracked ? 1 : 0;
      fNRayleigh = event.nRayleigh;
      fEOut = record.depositKernel / keV;
      fEvents->Fill();
      fIndex = 0;
      for (const auto& site : event.sites) {
        fX = site.position.x() / mm;
        fY = site.position.y() / mm;
        fZ = site.position.z() / mm;
        fE0 = site.deposit / keV;
        fProcess = ProcessName(record, site);
        fENR = site.depositNR / keV;
        fSites->Fill();
        ++fIndex;
      }
      if (record.path != nullptr) {
        fIndex = 0;
        for (const auto& s : *record.path) {
          fX = s.position.x() / mm;
          fY = s.position.y() / mm;
          fZ = s.position.z() / mm;
          fVolume = s.volume;
          fMaterial = s.material;
          fProcess = s.process;
          fParticle = s.particle;
          fE0 = s.energyIn / keV;
          fEOut = s.energyOut / keV;
          fPath->Fill();
          ++fIndex;
        }
      }
    }

    void Close(const FmcRunInfo& info) override
    {
      fFile->cd();
      TNamed("mode", info.mode.c_str()).Write();
      TNamed("units", "energies in keV, lengths in mm").Write();
      TParameter<double>("primaries", static_cast<double>(info.primaries)).Write();
      TParameter<double>("kernel_calls", static_cast<double>(info.kernelCalls)).Write();
      TParameter<double>("weighted_events", static_cast<double>(info.weightedEvents)).Write();
      TParameter<double>("incomplete_rays", static_cast<double>(info.incompleteRays)).Write();
      TParameter<double>("roulette_skipped", static_cast<double>(info.rouletteSkipped)).Write();
      TParameter<double>("wall_seconds", info.wallSeconds).Write();
      auto* directory = fFile->mkdir("settings");
      directory->cd();
      for (const auto& [command, value] : info.settings) {
        std::string key = command.substr(1);
        for (auto& c : key) {
          if (c == '/') c = '.';
        }
        TNamed(key.c_str(), value.c_str()).Write();
      }
      fFile->cd();
      if (info.physics != nullptr) {
        // Cross-sections of Geant4: one row per value.
        auto* physics = new TTree("physics", "cross-sections of Geant4 (MeV, 1/cm, g/cm3)");
        std::string particle, material, process;
        double density = 0., energy = 0., value = 0.;
        physics->Branch("particle", &particle);
        physics->Branch("material", &material);
        physics->Branch("density", &density);
        physics->Branch("process", &process);
        physics->Branch("energy", &energy);
        physics->Branch("value", &value);
        const std::pair<const char*, const FmcPhysicsTables::Particle*> particles[] = {
          {"gamma", &info.physics->gamma}, {"neutron", &info.physics->neutron}};
        for (const auto& [name, table] : particles) {
          particle = name;
          for (const auto& entry : table->materials) {
            material = entry.name;
            density = entry.density;
            for (const auto& curve : entry.curves) {
              process = curve.process;
              for (std::size_t i = 0; i < table->energy.size(); ++i) {
                energy = table->energy[i];
                value = curve.value[i];
                physics->Fill();
              }
            }
          }
        }
      }
      fFile->Write();
      fFile->Close();
      delete fFile;
    }

  private:
    TFile* fFile = nullptr;
    TTree* fEvents = nullptr;
    TTree* fSites = nullptr;
    TTree* fPath = nullptr;
    Long64_t fEvent = 0;
    int fPrimary = 0, fNScatter = 0, fNPassive = 0, fNSites = 0, fIndex = 0, fTracked = 0;
    int fNRayleigh = 0;
    double fENR = 0.;
    double fWeight = 0., fPm = 1., fP[5] = {0., 0., 0., 0., 0.}, fE0 = 0., fEOut = 0., fX = 0., fY = 0., fZ = 0.;
    std::string fParticle, fVolume, fMaterial, fProcess;
};
#endif

bool EndsWith(const std::string& text, const std::string& ending)
{
  return text.size() >= ending.size()
         && text.compare(text.size() - ending.size(), ending.size(), ending) == 0;
}
}  // namespace

void FmcVWriter::InitialiseLibraries()
{
#ifdef FMC_WITH_ROOT
  ROOT::GetROOT();
#endif
}

std::unique_ptr<FmcVWriter> FmcVWriter::Create(const std::string& fileName,
                                               const std::string& format)
{
  std::string chosen = format;
  if (chosen.empty()) {
    if (EndsWith(fileName, ".h5") || EndsWith(fileName, ".hdf5")) {
      chosen = "hdf5";
    }
    else if (EndsWith(fileName, ".root")) {
      chosen = "root";
    }
    else {
      chosen = "csv";
    }
  }
  if (chosen == "hdf5") {
#ifdef FMC_WITH_HDF5
    return std::make_unique<Hdf5Writer>(fileName);
#else
    G4Exception("FmcVWriter::Create", "fastmc042", FatalException,
                "fastmc was built without HDF5 (CMake option FMC_WITH_HDF5).");
#endif
  }
  if (chosen == "root") {
#ifdef FMC_WITH_ROOT
    return std::make_unique<RootWriter>(fileName);
#else
    G4Exception("FmcVWriter::Create", "fastmc043", FatalException,
                "fastmc was built without ROOT (CMake option FMC_WITH_ROOT).");
#endif
  }
  return std::make_unique<CsvWriter>(fileName);
}
